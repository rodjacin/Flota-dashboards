"""Genera dist/ para Cloudflare Workers (límite 25 MiB por archivo).

- Copia el sitio tal cual (index.html, gra-mad-nom-alc/, sab/, mushdrink/leads.json, ...).
- mushdrink/index.html: cada pestaña del array DOCS pasa a su propio archivo
  mushdrink/_tabNN.html (iframe src en vez de srcdoc).
- Si una pestaña sigue superando LIMIT, sus constantes de datos más grandes
  (const X = <JSON>) se sacan a mushdrink/_tabNN_X.js y se cargan antes del script.
No modifica el repositorio: solo escribe en dist/.
Uso en Cloudflare Pages: build command `python3 automatizacion/build_cloudflare.py`, output `dist`.
"""
import json, os, re, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, 'dist')
LIMIT = 20 * 1024 * 1024
SKIP = {'.git', '.github', 'dist', 'automatizacion', 'node_modules', '__pycache__'}


def reassemble_mushdrink():
    """Si mushdrink/index.html no existe pero hay index.part* lo reconstruye."""
    idx = os.path.join(ROOT, 'mushdrink', 'index.html')
    if os.path.exists(idx):
        return
    parts = sorted(
        os.path.join(ROOT, 'mushdrink', f)
        for f in os.listdir(os.path.join(ROOT, 'mushdrink'))
        if f.startswith('index.part')
    )
    if not parts:
        raise FileNotFoundError('No se encontró mushdrink/index.html ni index.part*')
    print(f'Reconstruyendo mushdrink/index.html desde {len(parts)} partes…')
    with open(idx, 'wb') as out:
        for p in parts:
            with open(p, 'rb') as f:
                shutil.copyfileobj(f, out)
    print(f'  → {os.path.getsize(idx)/1e6:.1f} MB')


def copy_site():
    reassemble_mushdrink()
    if os.path.exists(DIST):
        shutil.rmtree(DIST)
    os.makedirs(DIST)
    for name in os.listdir(ROOT):
        if name in SKIP or name.startswith('.'):
            continue
        src = os.path.join(ROOT, name)
        dst = os.path.join(DIST, name)
        if os.path.isdir(src):
            ignore = shutil.ignore_patterns('.*', '__pycache__', 'index.part*')
            shutil.copytree(src, dst, ignore=ignore)
        else:
            shutil.copy2(src, dst)


def externalize(doc, k, outdir):
    """Saca a .js las constantes JSON más grandes hasta que el doc quede bajo LIMIT."""
    dec = json.JSONDecoder()
    found = []
    for m in re.finditer(r'(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?=[\[{"])', doc):
        try:
            _, end = dec.raw_decode(doc, m.end())
        except ValueError:
            continue
        if end - m.end() > 256 * 1024:
            found.append((end - m.end(), m.group(1), m.end(), end))
    found.sort(reverse=True)
    pre, cuts = [], []
    size = len(doc.encode())
    for n, name, s, e in found:
        if size <= LIMIT:
            break
        fn = f'_tab{k:02d}_{name}.js'
        with open(os.path.join(outdir, fn), 'w', encoding='utf-8') as f:
            f.write(f'window.__D_{name}=' + doc[s:e] + ';')
        cuts.append((s, e, f'window.__D_{name}'))
        pre.append(f'<script src="{fn}"></script>')
        size -= n
    for s, e, rep in sorted(cuts, reverse=True):
        doc = doc[:s] + rep + doc[e:]
    if pre:
        tag = '\n'.join(pre)
        m = re.search(r'<head[^>]*>', doc, re.I)
        doc = doc[:m.end()] + tag + doc[m.end():] if m else tag + doc
    return doc


CHUNK = 12 * 1024 * 1024   # caracteres por trozo (< 25 MiB aun con acentos)
SAFARI_JSON_LIMIT = 500 * 1024  # Extraer consts JSON >= 500KB a application/json


def fix_safari_doc(doc):
    """Convierte TODAS las constantes JSON grandes dentro de <script> a <script type="application/json">.
    Safari falla ejecutando scripts >~1MB en iframes srcdoc. Para cada <script> ejecutable
    que contenga 'const X = <JSON grande>' (>= SAFARI_JSON_LIMIT), extrae cada constante a:
      <script type="application/json" id="__d_X">JSON</script>
    y reemplaza la asignación original por:
      const X = JSON.parse(document.getElementById('__d_X').textContent);
    Esto reduce el tamaño ejecutable del script a solo la lógica real."""
    dec = json.JSONDecoder()

    # Encontrar todos los <script> ejecutables
    for script_match in reversed(list(re.finditer(r'<script>(.*?)</script>', doc, re.DOTALL))):
        script_content = script_match.group(1)
        script_start = script_match.start()
        script_end = script_match.end()

        # Encontrar todas las constantes JSON grandes en este script
        replacements = []  # (json_start_in_content, json_end_in_content, name, decl_start_in_content)
        for m in re.finditer(r'(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*', script_content):
            json_pos = m.end()
            try:
                _, json_end_pos = dec.raw_decode(script_content, json_pos)
            except (ValueError, json.JSONDecodeError):
                continue
            json_size = json_end_pos - json_pos
            if json_size < SAFARI_JSON_LIMIT:
                continue
            replacements.append((m.start(), m.end(), json_pos, json_end_pos, m.group(1)))

        if not replacements:
            continue

        # Construir nuevo contenido del script: reemplazar JSON inline por JSON.parse(getElementById)
        # También recopilar los data scripts a insertar antes
        data_scripts = []
        new_content = script_content
        # Aplicar de atrás hacia adelante para no invalidar posiciones
        for decl_start, decl_end, json_start, json_end, name in sorted(replacements, reverse=True):
            eid = f'__d_{name}'
            json_text = script_content[json_start:json_end]
            # Reemplazar el valor JSON por JSON.parse(...)
            parse_expr = f'JSON.parse(document.getElementById(\'{eid}\').textContent)'
            new_content = new_content[:json_start] + parse_expr + new_content[json_end:]
            data_scripts.append(f'<script type="application/json" id="{eid}">{json_text}</script>')

        # Los data scripts se ponen ANTES del script ejecutable
        data_scripts_html = ''.join(reversed(data_scripts))
        new_script = data_scripts_html + '<script>' + new_content + '</script>'
        doc = doc[:script_start] + new_script + doc[script_end:]

    return doc


def split_mushdrink():
    """Contenedor Kometa (MDboot): el array DOCS se trocea en ficheros de texto y el navegador los une.
    Así cada pestaña sigue recibiendo su HTML completo (Evolución y Performance diario leen los datos de
    las demás pestañas) y ningún fichero supera el límite de Cloudflare."""
    p = os.path.join(DIST, 'mushdrink', 'index.html')
    h = open(p, encoding='utf-8').read()
    if 'MDboot(DOCS)' not in h:
        return split_mushdrink_antiguo(h, p)
    i = h.index('const DOCS=') + len('const DOCS=')
    dec = json.JSONDecoder()
    docs_orig, raw_len = dec.raw_decode(h[i:])
    e = i + raw_len
    # Aplicar fix para Safari: convertir scripts de datos grandes en application/json
    docs_fixed = [fix_safari_doc(d) for d in docs_orig]
    texto = json.dumps(docs_fixed, ensure_ascii=False).replace('</', '<\\/')
    outdir = os.path.dirname(p)
    names = []
    for k in range(0, len(texto), CHUNK):
        fn = f'_docs{k // CHUNK:02d}.txt'
        open(os.path.join(outdir, fn), 'w', encoding='utf-8').write(texto[k:k + CHUNK])
        names.append(fn)
    fin = h.index('MDboot(DOCS);', e) + len('MDboot(DOCS);')
    cargador = ('(async()=>{const P=' + json.dumps(names) + ';const b=document.getElementById("loading");if(b)b.classList.add("on");'
                'try{const t=(await Promise.all(P.map(u=>fetch(u,{cache:"no-cache"}).then(r=>{if(!r.ok)throw new Error(u+" "+r.status);return r.text();})))).join("");'
                'MDboot(JSON.parse(t));}catch(err){console.error(err);document.getElementById("stage").innerHTML='
                '\'<div style="padding:40px;text-align:center;color:#5E7471;font:14px Inter,system-ui">No se han podido cargar los datos del panel. Recarga la página.</div>\';}})();')
    # el resto del script de DOCS (si lo hubiera) se mantiene
    h = h[:h.rindex('const DOCS=', 0, i)] + cargador + h[fin:]
    open(p, 'w', encoding='utf-8').write(h)


def split_mushdrink_antiguo(h, p):
    i = h.index('const DOCS=') + len('const DOCS=')
    e = h.index('];\nconst stage', i) + 1
    docs = json.loads(h[i:e])
    outdir = os.path.dirname(p)
    names = []
    for k, d in enumerate(docs):
        if len(d.encode()) > LIMIT:
            d = externalize(d, k, outdir)
        fn = f'_tab{k:02d}.html'
        open(os.path.join(outdir, fn), 'w', encoding='utf-8').write(d)
        names.append(fn)
    h = h[:i] + json.dumps(names) + h[e:]
    h = h.replace("setTimeout(()=>{ f.srcdoc=doc; }, i===0?0:60);",
                  "setTimeout(()=>{ f.src=doc; }, i===0?0:60);")
    assert 'f.src=doc' in h, 'no se encontró el cargador de iframes'
    open(p, 'w', encoding='utf-8').write(h)


def check():
    big = []
    for dp, _, fs in os.walk(DIST):
        for f in fs:
            fp = os.path.join(dp, f)
            s = os.path.getsize(fp)
            if s > 25 * 1024 * 1024:
                big.append((fp, s))
    if big:
        for fp, s in big:
            print('DEMASIADO GRANDE', fp, round(s / 1e6, 1), 'MB')
        sys.exit(1)


if __name__ == '__main__':
    copy_site()
    split_mushdrink()
    check()
    tot = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(DIST) for f in fs)
    n = sum(len(fs) for _, _, fs in os.walk(DIST))
    print(f'dist listo: {n} archivos, {tot/1e6:.1f} MB')
