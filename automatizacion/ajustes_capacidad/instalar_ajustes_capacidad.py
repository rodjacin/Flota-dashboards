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


# ---------------------------------------------------------------------------------------------
# Aviso desde HD «con cupo libre»: los pedidos con aviso > 6 min confirmados cuando NO había cupo
# libre de riders en la tienda (pedidos en curso >= riders trabajando ±30 min, mismo criterio que
# «Evolución del negocio») no cuentan en el aviso medio de «Operativa restaurantes» ni en el aviso
# HD por franja de «Proyección vs mes anterior». El recuento de la columna (n/N sobre los pedidos
# >45 min) cuenta solo los pedidos con aviso > 6 min CON cupo libre de riders.
AV_UMB = 360        # 6 min
OCUP = 28 * 60      # un pedido ocupa la flota 28 min desde que se crea
def _grab(doc, name):
    m = re.search(r'(?:const|let|var)\s+' + name + r'\s*=\s*', doc)
    if not m: return None, None, None
    v, e = json.JSONDecoder().raw_decode(doc[m.end():])
    return v, m.end(), m.end() + e

def _sec(s):
    import calendar
    return calendar.timegm((int(s[0:4]), int(s[5:7]), int(s[8:10]), int(s[11:13]), int(s[14:16]), int(s[17:19]), 0, 0, 0))

def sin_cupo(AV, AGG):
    """{fecha: {código: [índices de pedidos con aviso > 6 min sin cupo libre]}}"""
    data = (AGG or {}).get('data', {})
    out = {}
    for D, byC in AV.items():
        for c, L in byC.items():
            dat = data.get(f'{c}|{D}')
            if dat is None: continue          # sin datos de riders ese día: no se marca nada
            sl = {}
            for i in range(0, len(dat), 3):
                k = dat[i + 1]; k = k + 96 if k < 28 else k
                sl.setdefault(k, set()).add(dat[i])
            occ = [(_sec(o[2]), _sec(o[2]) + OCUP) for o in L]
            idx = []
            for n, o in enumerate(L):
                if (o[3] or 0) <= AV_UMB: continue
                t = _sec(o[1]); busy = sum(1 for a, b in occ if a <= t < b)
                s = (int(o[1][11:13]) * 60 + int(o[1][14:16])) // 15; s = s + 96 if s < 28 else s
                u = set()
                for k in range(s - 2, s + 3): u |= sl.get(k, set())
                if len(u) == 0 or busy >= len(u): idx.append(n)
            if idx: out.setdefault(D, {})[c] = idx
    return out

def ajustar_operativa(docs, root):
    """Operativa restaurantes:
    - «Rep. únicos pico» pasa a ser el nº de repartidores que entregaron MÁS de 3 pedidos de 20:00 a 23:00
      (hora de entrega; datos por pedido de STK, días con stacking guardado).
    - «Moteros teóricos» pasa a ser el mayor nº de riders necesarios proyectados en las medias horas de
      20:00 a 23:00 (columna Riders de proyeccion_pedidos.csv), en las fechas con proyección cargada.
    - El pop-up de «Aviso desde HD» muestra el nº de cada pedido."""
    kO = next((n for n, d in enumerate(docs) if re.search(r'(?:const|let|var)\s+AVHD\s*=', d)), None)
    kS = next((n for n, d in enumerate(docs) if re.search(r'(?:const|let|var)\s+STK\s*=\s*\{"riders"', d)), None)
    if kO is None:
        print('Aviso: falta AVHD; no se ajusta Operativa restaurantes.'); return
    d = docs[kO]
    reps = [
        ('<th class="l">Fecha y hora confirmado</th><th class="l">Fecha y hora solicitado</th><th>Aviso desde HD</th>',
         '<th class="l">Nº pedido</th><th class="l">Fecha y hora confirmado</th><th class="l">Fecha y hora solicitado</th><th>Aviso desde HD</th>'),
        ("return `<tr><td class=\"l\">${f(o[1])}</td><td class=\"l\">${f(o[2])}</td>",
         "return `<tr><td class=\"l\">${o[0]??'—'}</td><td class=\"l\">${f(o[1])}</td><td class=\"l\">${f(o[2])}</td>"),
        ("tip:'Moteros teóricos del simulador en la media hora pico'",
         "tip:'Mayor nº de riders necesarios proyectados en las medias horas de 20:00 a 23:00 (proyección de pedidos); en días sin proyección, moteros del simulador'"),
        ("tip:'Repartidores distintos activos en la hora pico (media diaria)'",
         "tip:'Nº de repartidores que entregaron más de 3 pedidos de 20:00 a 23:00 (media de los días del filtro)'"),
    ]
    for a, b in reps:
        if b in d: continue
        if a in d: d = d.replace(a, b)
        else: print('Aviso (Operativa):', a[:60], 'no encontrado')
    # --- recálculo de realPeak (riders con >3 entregas 20–23 h) desde STK ---
    nR = nT = 0
    stkMap = {}
    if kS is not None:
        STK = _grab(docs[kS], 'STK')[0]
        for D, byC in (STK.get('D') or {}).items():
            for c, L in byC.items():
                cnt = {}
                for k in range(0, len(L) - 5, 6):
                    dl = L[k + 5]
                    if 46800 <= dl < 57600:
                        cnt[L[k]] = cnt.get(L[k], 0) + 1
                stkMap[(str(c), D)] = sum(1 for v in cnt.values() if v > 3)
    # --- recálculo de teoDate (máx. Riders proyectados 20:00–22:30) desde el CSV de proyección ---
    proyMap = {}
    pcsv = os.path.join(root, 'proyeccion_pedidos.csv')
    if os.path.isfile(pcsv):
        import csv as _csv
        with open(pcsv, encoding='utf-8-sig') as fh:
            for row in _csv.DictReader(fh):
                if (row.get('Hora') or '') < '20:00' or (row.get('Hora') or '') > '22:30': continue
                try: r = int(float(row.get('Riders') or 0))
                except ValueError: continue
                key = (str(row['ID']), row['Fecha'])
                if r > proyMap.get(key, -1): proyMap[key] = r
    DS, s0, e0 = _grab(d, 'DS')
    for r in DS.get('rows', []):
        key = (str(r.get('code')), r.get('date'))
        if key in stkMap and r.get('realPeak') != stkMap[key]: r['realPeak'] = stkMap[key]; nR += 1
        if key in proyMap and r.get('teoDate') != proyMap[key]: r['teoDate'] = proyMap[key]; nT += 1
    d = d[:s0] + json.dumps(DS, ensure_ascii=False, separators=(',', ':')) + d[e0:]
    docs[kO] = d
    print(f'Operativa ajustada: realPeak recalculado en {nR} filas (riders >3 entregas 20–23 h) · '
          f'teoDate en {nT} filas (máx. riders proyectados 20–23 h).')


def ajustar_aviso(docs):
    kO = next((n for n, d in enumerate(docs) if re.search(r'(?:const|let|var)\s+AVHD\s*=', d)), None)
    kA = next((n for n, d in enumerate(docs) if re.search(r'(?:const|let|var)\s+AGG\s*=', d)), None)
    if kO is None or kA is None:
        print('Aviso: faltan AVHD o AGG; no se ajusta el aviso desde HD.'); return
    AV, s0, e0 = _grab(docs[kO], 'AVHD'); AGG, _, _ = _grab(docs[kA], 'AGG')
    SC = sin_cupo(AV, AGG)
    nsc = sum(len(v) for x in SC.values() for v in x.values())
    # 1) Operativa restaurantes: se marcan los pedidos y se excluyen del aviso medio
    d = docs[kO]
    d = re.sub(r'\n?/\*AVSC\*/.*?/\*/AVSC\*/', '', d, flags=re.S)
    AV, s0, e0 = _grab(d, 'AVHD')
    j = e0 + (1 if d[e0:e0 + 1] == ';' else 0)
    bloque = ('\n/*AVSC*/const AVSC=' + json.dumps(SC, separators=(',', ':')) +
              ';(function(){for(const D in AVSC){const X=AVHD[D];if(!X)continue;for(const c in AVSC[D]){const L=X[c];if(!L)continue;'
              'for(const i of AVSC[D][c])if(L[i])L[i].sc=1;}}})();/*/AVSC*/')
    d = d[:j] + bloque + d[j:]
    reps = [
        # inStore debe ser true cuando HAY cupo libre (pedido NO está en AVSC/sin_cupo)
        ("oc.inStore=avscIdx.has(i);", "oc.inStore=!avscIdx.has(i);"),
        ("function avhdMean(list){ if(!list.length) return null; let s=0; for(const o of list) s+=o[3]; return s/list.length/60; }",
         "function avhdMean(list){ let s=0,n=0; for(const o of list){ if(o.sc) continue; s+=o[3]; n++; } return n?s/n/60:null; }"),
        ("if(o[3]>600) k++;", "if(o[3]>600&&!o.sc) k++;"),
        # el recuento de la columna pasa de >10 min a >6 min, siempre solo con cupo libre de riders
        ("if(o[3]>600&&!o.sc) k++;", "if(o[3]>360&&!o.sc) k++;"),
        ("tuvieron Aviso desde HD >10 min (", "tuvieron Aviso desde HD >6 min ("),
        ("${m>10?'hi':''}", "${m>6?'hi':''}"),
        ("' pedidos · media '+avhdFmt(avhdMean(L));",
         "' pedidos · media '+avhdFmt(avhdMean(L))+(L.filter(o=>o.sc).length?' · '+L.filter(o=>o.sc).length+' con aviso >6 min sin cupo libre de riders (fuera de la media)':'');"),
        ("tip:'Minutos medios entre la hora en que el pedido se confirma",
         "tip:'Sin contar los pedidos con aviso >6 min confirmados cuando no había cupo libre de riders en la tienda (pedidos en curso ≥ riders trabajando ±30 min). Minutos medios entre la hora en que el pedido se confirma"),
    ]
    for a, b in reps:
        if b in d: continue
        if a in d: d = d.replace(a, b)
        else: print('Aviso: no se encontró en Operativa restaurantes:', a[:60])
    docs[kO] = d
    # 2) Proyección vs mes anterior: aviso HD por franja (M-1) sin esos pedidos
    kP = next((n for n, x in enumerate(docs) if re.search(r'(?:const|let|var)\s+A\s*=\s*\{"P"', x)), None)
    if kP is not None:
        A, a0, a1 = _grab(docs[kP], 'A'); cambios = 0
        for f, byC in (A.get('M') or {}).items():
            for c, slots in byC.items():
                L = (AV.get(f) or {}).get(c) or []
                if not L: continue
                excl = set((SC.get(f) or {}).get(c) or [])
                acc = {}
                for n, o in enumerate(L):
                    if n in excl: continue
                    hh, mm = int(o[1][11:13]), int(o[1][14:16]); s = hh * 2 + (1 if mm >= 30 else 0) + (48 if hh < 7 else 0)
                    acc.setdefault(str(s), []).append(o[3])
                for s, v in slots.items():
                    if not isinstance(v, list) or len(v) < 4: continue
                    x = acc.get(s); nv = round(sum(x) / len(x) / 60, 1) if x else None
                    if v[3] != nv: v[3] = nv; cambios += 1
        dp = docs[kP]
        dp = dp[:a0] + json.dumps(A, ensure_ascii=False, separators=(',', ':')) + dp[a1:]
        a, b = ("Media desde que el cliente confirma el pedido hasta que llega a la API de HD, pedidos de la franja.",
                "Media desde que el cliente confirma el pedido hasta que llega a la API de HD, pedidos de la franja, sin los pedidos con aviso >6 min confirmados cuando no había cupo libre de riders en la tienda.")
        if b not in dp and a in dp: dp = dp.replace(a, b)
        docs[kP] = dp
        print(f'Aviso HD ajustado: {nsc} pedidos >6 min sin cupo libre excluidos · {cambios} franjas M-1 recalculadas en «Proyección vs mes anterior».')
    else:
        print(f'Aviso HD ajustado en Operativa restaurantes: {nsc} pedidos >6 min sin cupo libre excluidos.')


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

    # Detectar si el JSON parser solo leyó parte del DOCS array (ocurre cuando el array
    # es muy grande, con docs que contienen binarios o caracteres no-UTF8).
    # En ese caso, buscar el marcador directamente en el HTML crudo.
    full_docs_parsed = True
    if k is None:
        # Buscar el marcador en el HTML crudo para saber si ya existe fuera del rango parseado
        mark_in_raw = html.find('"' + MARK)
        if mark_in_raw >= i0:
            print(f'Aviso: el parser JSON leyó {len(docs)} docs pero el marcador existe en el HTML crudo. '
                  f'El DOCS array es demasiado grande para parsear completo. Se actualiza in-situ.')
            full_docs_parsed = False
            # Localizar el bloque del doc en el HTML crudo y reemplazarlo
            # El doc empieza con: ",\n"<!-- AJUSTES_CAPACIDAD --> o bien [\n"<!-- si es el primero
            sep_before = html.rfind('",\n"', i0, mark_in_raw)
            if sep_before < 0:
                sep_before = html.rfind('[\n"', i0, mark_in_raw)
                doc_start = sep_before + 3
            else:
                doc_start = sep_before + 4
            # El doc termina en la siguiente: ",\n" o bien "\n] (fin de array)
            sep_after = html.find('",\n"', mark_in_raw)
            end_arr = html.find('"\n]', mark_in_raw)
            if sep_after < 0 or (end_arr >= 0 and end_arr < sep_after):
                doc_end = end_arr
            else:
                doc_end = sep_after
            # Reconstruir buscando el data-i del botón para saber k
            m_btn = re.search(r'<div class="tabs">(.*?)</div>', html, re.S)
            if m_btn:
                btns = re.findall(r'<button class="tab[^"]*" data-i="(\d+)">([^<]*)</button>', m_btn.group(1))
                k_raw = next((int(i) for i, t in btns if t.strip() == NOMBRE), None)
            else:
                k_raw = None
            k = k_raw if k_raw is not None else len(docs)  # fallback
            # El contenido actual del doc en raw (lo que está entre las comillas)
            raw_doc_content = html[doc_start:doc_end]
            # El nuevo contenido codificado como JSON string interior (sin las comillas externas)
            new_doc_encoded = json.dumps(doc, ensure_ascii=False)[1:-1].replace('</', '<\\/')
            if raw_doc_content == new_doc_encoded:
                accion = f'sin cambios (pestaña {k}, modo raw)'
                out = html
            else:
                out = html[:doc_start] + new_doc_encoded + html[doc_end:]
                accion = f'actualizada in-situ (pestaña {k}, modo raw)'
        else:
            docs.append(doc); k = len(docs) - 1; accion = f'añadida como pestaña {k}'

    if full_docs_parsed:
        if k is not None and docs[k] != doc:
            docs[k] = doc; accion = f'actualizada (pestaña {k})'
        elif k is not None:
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
        if idx != k:
            # El botón ya existe con un data-i distinto al contado por el parser JSON
            # (puede ocurrir cuando el DOCS array es muy grande y el parser solo lee parte de él).
            # Si el botón existe, confiamos en él: el contenido ya está en la posición correcta.
            print(f'Aviso: el botón «{NOMBRE}» apunta a data-i={idx} y el parser JSON contó la posición {k}; se usa data-i={idx}.')
            k = idx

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
    ser_len = len(ser) if full_docs_parsed else 0
    if 'MD_DOCS' not in out[:i0] + out[i0 + ser_len:]:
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
        try:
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
        except Exception as exc:
            print(f'Aviso: no se pudo añadir la gráfica de stacking (DOCS demasiado grande para parsear completo): {exc}')

    # aviso desde HD con cupo libre (Operativa restaurantes y Proyección vs mes anterior)
    try:
        i2 = out.index('const DOCS=') + len('const DOCS=')
        docs3, e2 = json.JSONDecoder().raw_decode(out[i2:])
        antes = list(docs3)
        ajustar_operativa(docs3, os.path.dirname(path))
        ajustar_aviso(docs3)
        if docs3 != antes:
            out = out[:i2] + json.dumps(docs3, ensure_ascii=False).replace('</', '<\\/') + out[i2 + e2:]
    except Exception as exc:
        print(f'Aviso: no se pudo aplicar ajuste de operativa/aviso HD (DOCS demasiado grande para parsear completo): {exc}')

    if out != html:
        open(path, 'w', encoding='utf-8').write(out)
    print(f'«{NOMBRE}» {accion} · {path}')


if __name__ == '__main__':
    main()
