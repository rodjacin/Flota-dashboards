#!/usr/bin/env python3
"""
MushDrink · columna «Prioridad HD» en «Operativa restaurantes» (docs[3]).

Prioridad HD = % de pedidos que salen «En camino» fuera del orden de antigüedad de la solicitud del cliente:
dentro del mismo restaurante y día operativo (07:00→06:59), un pedido sale «fuera de orden» si, cuando sale En camino,
hay otro pedido solicitado más de 2 min antes que todavía no ha salido (sale más de 2 min después). Solo pedidos entregados.
El pop-up por restaurante muestra el % por tramo horario de 1 h (hora a la que el pedido sale En camino).

Datos: cada fila de DS.rows lleva `pri` = [hora, pedidos, fuera, hora, pedidos, fuera, …].
  · días ya cargados: se rellenan desde mushdrink/prioridad_hd.json ({fecha: {código: [h,n,f,…]}}) (consulta a Grafana);
  · días nuevos: los calcula mushdrink_dia.py (ds_rows) con la misma definición.
Este script añade la columna, el total y el pop-up (idempotente) y rellena `pri` de los días del JSON:
    python3 automatizacion/mushdrink_prioridad_hd.py [mushdrink/index.html] [mushdrink/prioridad_hd.json]
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
J = lambda v: json.dumps(v, ensure_ascii=False, separators=(',', ':'))
MARCA = '/*PRIORIDAD_HD_V1*/'
ALIAS = {99954: 13826}

CSS = """
  td.pri{cursor:pointer;text-decoration:underline dotted;text-underline-offset:3px}
  td.pri:hover{color:var(--accent)}
  #priOv .avhd-box{max-width:560px}
  #priOv td.r{text-align:right;font-variant-numeric:tabular-nums}
"""

JS = MARCA + r"""
// pri por fila: [hora En camino, pedidos, fuera de orden, …]
function priAdd(a,r){ if(!r.pri) return; const h=a._pri||(a._pri={n:new Array(24).fill(0),f:new Array(24).fill(0)});
  for(let i=0;i+2<r.pri.length;i+=3){ h.n[r.pri[i]]+=r.pri[i+1]; h.f[r.pri[i]]+=r.pri[i+2]; } }
function priMerge(list){ const h={n:new Array(24).fill(0),f:new Array(24).fill(0)}; let any=false;
  for(const x of list){ if(!x) continue; any=true; for(let i=0;i<24;i++){h.n[i]+=x.n[i];h.f[i]+=x.f[i];} } return any?h:null; }
function priN(h){ return h?h.n.reduce((s,v)=>s+v,0):0; }
function priPct(h){ const n=priN(h); return n?h.f.reduce((s,v)=>s+v,0)/n*100:null; }
function priFmt(v){ return v==null?'—':v.toLocaleString('es-ES',{minimumFractionDigits:1,maximumFractionDigits:1})+'%'; }
function priOpen(title,h){
  let ov=document.getElementById('priOv');
  if(!ov){ov=document.createElement('div');ov.id='priOv';ov.className='avhd-ov';
    ov.innerHTML='<div class="avhd-box"><div class="avhd-hd"><b id="priT"></b><span id="priS"></span><button id="priX">Cerrar</button></div><div class="avhd-bd"><p style="margin:0 0 8px;font-size:.88em;color:var(--t2)">% de pedidos que salen En camino con otro pedido solicitado más de 2 min antes (en el mismo restaurante) todavía sin salir. Tramo = hora a la que el pedido sale En camino.</p><table><thead><tr><th class="l">Tramo horario</th><th class="r">Pedidos</th><th class="r">Fuera de orden</th><th class="r">% fuera de orden</th></tr></thead><tbody id="priB"></tbody></table></div></div>';
    document.body.appendChild(ov);
    ov.addEventListener('click',e=>{if(e.target===ov||e.target.id==='priX')ov.classList.remove('on');});
    document.addEventListener('keydown',e=>{if(e.key==='Escape')ov.classList.remove('on');});}
  const p2=x=>String(x).padStart(2,'0');
  document.getElementById('priT').textContent=title;
  document.getElementById('priS').textContent=h?priN(h)+' pedidos · '+priFmt(priPct(h))+' fuera de orden':'';
  const rows=[];
  if(h) for(let k=0;k<24;k++){ const i=(k+7)%24; if(!h.n[i]) continue;
    rows.push(`<tr><td class="l">${p2(i)}:00–${p2((i+1)%24)}:00</td><td class="r">${h.n[i]}</td><td class="r">${h.f[i]}</td><td class="r"><b>${priFmt(h.f[i]/h.n[i]*100)}</b></td></tr>`); }
  document.getElementById('priB').innerHTML=rows.join('')||'<tr><td class="l muted" colspan="4">Sin datos de prioridad para este filtro.</td></tr>';
  ov.classList.add('on');
}
"""

COL = ("  {k:'pri', l:'Prioridad HD', tip:'% de pedidos que salen En camino fuera del orden de antigüedad de la solicitud del cliente: "
       "al salir, hay otro pedido del mismo restaurante solicitado más de 2 min antes que todavía no ha salido (más de 2 min después). "
       "Solo pedidos entregados; día operativo 07:00–06:59. Pulsa la cifra para ver el % por tramo horario de 1 h (hora de salida En camino). "
       "Solo hay dato desde el 04/11 (Kometa · Grafana).', sort:'pri'},\n")

PARCHES = [
    ("  {k:'rep',  l:'T. medio reparto'", COL, 'antes'),
    ("    kadd(a,r); kadd(G,r);", " priAdd(a,r);", 'despues'),
    ("_pin:pinList(String(a.code),a._d||[]), pin:null,", " _pri:a._pri||null, pri:null,", 'despues'),
    ("for(const r of out){ r.pin=pinMean(r._pin); }", " for(const r of out){ r.pri=priPct(r._pri); }", 'despues'),
    ("${pinFmt(r.pin)}</td>`:`<td class=\"muted\">—</td>`)+",
     "\n      (r._pri?`<td class=\"pri\" data-c=\"${r.code}\" title=\"${priN(r._pri)} pedidos · pulsa para ver el % por tramo horario\">${priFmt(r.pri)}</td>`:`<td class=\"muted\">—</td>`)+", 'despues'),
    ("<td class=\"pin\" id=\"pinTot\">${pinFmt(pinMean(out.flatMap(r=>r._pin||[])))}</td>",
     "<td class=\"pri\" id=\"priTot\">${priFmt(priPct(priMerge(out.map(r=>r._pri))))}</td>", 'despues'),
    ("  tb.querySelectorAll('td.pin').forEach(",
     "  tb.querySelectorAll('td.pri').forEach(td=>td.onclick=()=>{const r=out.find(x=>String(x.code)===td.dataset.c); if(r) priOpen(r.name+' · Prioridad HD',r._pri);});\n", 'antes'),
    ("  {const fp=document.getElementById('pinTot');",
     "  {const fq=document.getElementById('priTot'); if(fq) fq.onclick=()=>priOpen('Todos los restaurantes del filtro · Prioridad HD',priMerge(out.map(r=>r._pri)));}\n", 'antes'),
]


def parchea(doc):
    """Añade columna, total y pop-up a docs[3] (idempotente). Devuelve (doc, añadido)."""
    if MARCA in doc:
        return doc, False
    for ancla, txt, pos in PARCHES:
        if doc.count(ancla) != 1:
            sys.exit(f'mushdrink_prioridad_hd: ancla no encontrada o repetida ({doc.count(ancla)}): {ancla[:70]}')
        doc = doc.replace(ancla, (txt + ancla) if pos == 'antes' else (ancla + txt))
    doc = doc.replace('colspan="28" class="empty"', 'colspan="29" class="empty"')
    doc = doc.replace('</style>', CSS + '</style>', 1)
    i = doc.index('/*__AVHD__*/')
    doc = doc[:i] + JS + '\n' + doc[i:]
    return doc, True


def rellena(doc, datos):
    """Escribe `pri` en DS.rows con los datos {fecha: {código: [h,n,f,…]}}."""
    m = re.search(r'const DS\s*=\s*', doc)
    ds, e = json.JSONDecoder().raw_decode(doc[m.end():])
    D = {}
    for f, d in datos.items():
        for c, L in d.items():
            c = ALIAS.get(int(c), int(c)); old = D.setdefault(f, {}).get(c)
            if old:   # dos códigos de Grafana para el mismo restaurante: se suman por hora
                acc = {}
                for L2 in (old, L):
                    for i in range(0, len(L2), 3):
                        a = acc.setdefault(L2[i], [0, 0]); a[0] += L2[i + 1]; a[1] += L2[i + 2]
                L = [x for h in sorted(acc) for x in (h, acc[h][0], acc[h][1])]
            D[f][c] = L
    n = 0
    for r in ds['rows']:
        L = D.get(r['date'], {}).get(int(r['code']))
        if L:
            r['pri'] = L; n += 1
    return doc[:m.end()] + J(ds) + doc[m.end() + e:], n


SQL = """with o as (select s.second_external_id code, p.ordered_at oa, p.ongoing_at og
  from mushdrinks.raw_pickups p join mushdrinks.raw_stores s on s.id=p.store_id
  where p.delivered_at>0 and p.ongoing_at>p.ordered_at and p.ongoing_at-p.ordered_at<=7200
    and p.ordered_at>=extract(epoch from timestamp '{a} 07:00') and p.ordered_at<extract(epoch from timestamp '{b} 07:00'))
select code, extract(hour from to_timestamp(og) at time zone 'Europe/Madrid')::int h, count(*) n,
  count(*) filter (where exists(select 1 from o o2 where o2.code=o.code and o2.oa<o.oa-120 and o2.og>o.og+120)) f
from o group by 1,2"""


def backfill(desde, hasta, salida):
    """Calcula prioridad por día con la API de Grafana (GRAFANA_URL / GRAFANA_TOKEN) y la guarda en `salida` (JSON)."""
    import datetime, urllib.request
    url, tok = os.environ.get('GRAFANA_URL', 'https://grafana-mushdrinks.nexus-software.es'), os.environ.get('GRAFANA_TOKEN')
    if not tok:
        sys.exit('Falta GRAFANA_TOKEN')
    res = json.load(open(salida, encoding='utf-8')) if os.path.exists(salida) else {}
    d, fin = datetime.date.fromisoformat(desde), datetime.date.fromisoformat(hasta)
    while d <= fin:
        a, b = d.isoformat(), (d + datetime.timedelta(days=1)).isoformat()
        body = {'queries': [{'refId': 'A', 'datasource': {'uid': 'efaxfjprp5eyoa'}, 'rawSql': SQL.format(a=a, b=b), 'format': 'table'}],
                'from': '0', 'to': '9999999999999'}
        req = urllib.request.Request(url.rstrip('/') + '/api/ds/query', data=json.dumps(body).encode(),
                                     headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + tok})
        v = json.load(urllib.request.urlopen(req, timeout=300))['results']['A']['frames'][0]['data']['values']
        day = {}
        for c, h, n, f in zip(*v):
            day.setdefault(str(int(c)), []).extend([int(h), int(n), int(f)])
        res[a] = day
        print(a, sum(len(x) // 3 for x in day.values()), 'entradas')
        d += datetime.timedelta(days=1)
    json.dump(res, open(salida, 'w', encoding='utf-8'), separators=(',', ':'))


def main():
    if len(sys.argv) > 3 and sys.argv[1] == '--backfill':
        # python3 mushdrink_prioridad_hd.py --backfill 2026-11-04 2026-12-08 [mushdrink/prioridad_hd.json]
        return backfill(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else os.path.join(HERE, '..', 'mushdrink', 'prioridad_hd.json'))
    p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'mushdrink', 'index.html')
    jp = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(p)), 'prioridad_hd.json')
    h = open(p, encoding='utf-8').read()
    i0 = h.index('const DOCS=') + len('const DOCS=')
    docs, e0 = json.JSONDecoder().raw_decode(h[i0:])
    docs[3], nuevo = parchea(docs[3])
    n = 0
    if os.path.exists(jp):
        docs[3], n = rellena(docs[3], json.load(open(jp, encoding='utf-8')))
    body = "[" + ",\n".join(json.dumps(x, ensure_ascii=False).replace("</", "<\\/") for x in docs) + "]"
    open(p, 'w', encoding='utf-8').write(h[:i0] + body + h[i0 + e0:])
    print(f"mushdrink_prioridad_hd: {'columna añadida · ' if nuevo else ''}{n} filas restaurante-día con prioridad")


if __name__ == '__main__':
    main()
