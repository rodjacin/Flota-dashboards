"""Añade (o actualiza) la pestaña «Ajustes de Capacidad» en el panel MushDrink.

- Inserta la plantilla con los datos de 2025 (cap25.json) al FINAL del array DOCS de
  mushdrink/index.html, para no mover las pestañas que mushdrink_dia.py actualiza por posición.
- Añade el botón oculto de la pestaña y, si existe el contenedor por secciones (SECCIONES),
  la coloca en «Planificación» justo después de «Proyección vs mes anterior».
- Es idempotente: si la pestaña ya está, solo la actualiza; si no cambia nada, no escribe.
Uso: python3 automatizacion/ajustes_capacidad/instalar_ajustes_capacidad.py [ruta/a/mushdrink/index.html]
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MARK = '<!-- AJUSTES_CAPACIDAD -->'
NOMBRE = 'Ajustes de Capacidad'


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'mushdrink', 'index.html')
    html = open(path, encoding='utf-8').read()
    tpl = open(os.path.join(HERE, 'plantilla_ajustes_capacidad.html'), encoding='utf-8').read()
    cap = open(os.path.join(HERE, 'cap25.json'), encoding='utf-8').read().strip()
    json.loads(cap)  # valida
    assert tpl.startswith(MARK) and '/*CAP25*/null' in tpl, 'plantilla no válida'
    doc = tpl.replace('/*CAP25*/null', cap)

    i0 = html.index('const DOCS=') + len('const DOCS=')
    docs, e0 = json.JSONDecoder().raw_decode(html[i0:])
    k = next((n for n, d in enumerate(docs) if d.startswith(MARK)), None)
    if k is None:
        docs.append(doc); k = len(docs) - 1; accion = f'añadida como pestaña {k}'
    elif docs[k] != doc:
        docs[k] = doc; accion = f'actualizada (pestaña {k})'
    else:
        accion = f'sin cambios (pestaña {k})'
    ser = json.dumps(docs, ensure_ascii=False).replace('</', '<\\/')
    out = html[:i0] + ser + html[i0 + e0:]

    # botón oculto de la pestaña
    m = re.search(r'<div class="tabs">(.*?)</div>', out, re.S)
    assert m, 'no se encontró <div class="tabs">'
    botones = re.findall(r'<button class="tab[^"]*" data-i="(\d+)">([^<]*)</button>', m.group(1))
    if not any(t.strip() == NOMBRE for _, t in botones):
        mx = max(int(i) for i, _ in botones)
        if mx != k - 1:
            print(f'Aviso: el último botón es data-i={mx} y la pestaña es la {k}')
        nuevo = f'<button class="tab" data-i="{k}">{NOMBRE}</button>'
        out = out[:m.end(1)] + nuevo + out[m.end(1):]
    else:
        idx = [int(i) for i, t in botones if t.strip() == NOMBRE][0]
        assert idx == k, f'el botón «{NOMBRE}» apunta a data-i={idx} y la pestaña es la {k}'

    # sección Planificación (contenedor por secciones)
    ms = re.search(r"(\{k:'plan',n:'Planificaci[^']*',t:\[)([^\]]*)(\])", out)
    if ms and NOMBRE not in ms.group(2):
        items = ms.group(2)
        mp = re.search(r"'Proyecci[^']*mes anterior'", items)
        items = items[:mp.end()] + f",'{NOMBRE}'" + items[mp.end():] if mp else items + f",'{NOMBRE}'"
        out = out[:ms.start(2)] + items + out[ms.end(2):]
        print('Añadida a la sección Planificación.')
    elif not ms:
        print('Aviso: no hay SECCIONES en este index.html; la pestaña se muestra en la barra de pestañas.')

    # la pestaña lee los datos de las demás desde window.parent.MD_DOCS; los contenedores antiguos no lo exponen
    if 'MD_DOCS' not in out[:i0] + out[i0 + len(ser):]:
        ms2 = re.search(r"const stage=document\.getElementById\('stage'\);", out)
        if ms2:
            out = out[:ms2.end()] + 'window.MD_DOCS=window.MD_DOCS||DOCS;' + out[ms2.end():]
            print('Expuesto window.MD_DOCS en el contenedor.')
        else:
            print('Aviso: no se pudo exponer window.MD_DOCS; revisa que el contenedor lo defina.')

    # gráfica «% de pedidos puestos en camino en < 2 min» en la pestaña Agrupación de pedidos
    sp = os.path.join(HERE, 'stacking_2min.html')
    if os.path.exists(sp):
        snip = open(sp, encoding='utf-8').read()
        i1 = out.index('const DOCS=') + len('const DOCS=')
        docs2, e1 = json.JSONDecoder().raw_decode(out[i1:])
        ka = next((n for n, d in enumerate(docs2) if '<title>Agrupación de pedidos' in d), None)
        if ka is None:
            print('Aviso: no está la pestaña «Agrupación de pedidos»; no se añade la gráfica de stacking.')
        else:
            d = docs2[ka]
            d = re.sub(r'<!-- STK2MIN -->.*?<!-- /STK2MIN -->\n?', '', d, flags=re.S)
            j = d.rfind('</body>')
            d = (d[:j] + snip + d[j:]) if j >= 0 else d + snip
            if d != docs2[ka]:
                docs2[ka] = d
                ser2 = json.dumps(docs2, ensure_ascii=False).replace('</', '<\\/')
                out = out[:i1] + ser2 + out[i1 + e1:]
                print(f'Gráfica de stacking (< 2 min) añadida a «Agrupación de pedidos» (pestaña {ka}).')

    if out != html:
        open(path, 'w', encoding='utf-8').write(out)
    print(f'«{NOMBRE}» {accion} · {path}')


if __name__ == '__main__':
    main()
