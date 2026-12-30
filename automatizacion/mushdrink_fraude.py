#!/usr/bin/env python3
"""
MushDrink · columna «Fraude» en «Operativa restaurantes» (docs[3]), al lado de PIN.

Fraude = pedidos entregados con menos de 3 min entre En camino y Entregado («T. EN CAMINO» + «T. EN CLIENTE»).
Datos: FRD = {R: [riders], D: {fecha: {código: [rider, nº pedido, segundos, …]}},
             T: {fecha: {rider: [entregados, con menos de 3 min]}}}  (todos los restaurantes, para las últimas 2 semanas).
mushdrink_dia.py llama a fraude_directo() cada día; para cargar un día suelto desde su export «Raw data»:
    python3 automatizacion/mushdrink_fraude.py mushdrink/index.html AAAA-MM-DD raw.csv
"""
import json, os, re, sys

MARCA = '/*__FRAUDE__*/'
SEG = 180
J = lambda v: json.dumps(v, ensure_ascii=False, separators=(',', ':'))

CSS = """
  td.fra{cursor:pointer;text-decoration:underline dotted;text-underline-offset:3px}
  td.fra:hover{color:var(--accent)}
  #fraOv td.r{text-align:right;font-variant-numeric:tabular-nums}
  #fraOv td.n{white-space:normal;word-break:break-word}
"""

JS = MARCA + r"""/*FRAUDE_V2*/
function fraList(code,dates){ let out=null; for(const d of dates){ const day=(FRD.D||{})[d]; if(!day) continue; out=out||[];
  const x=day[code]||[]; for(let i=0;i+3<=x.length;i+=3) out.push([x[i],x[i+1],x[i+2],d]); } return out; }
// ventana de 14 días que termina en el último día con datos de las fechas elegidas
function fraVentana(dates){ const con=dates.filter(d=>(FRD.T||{})[d]).sort(); if(!con.length) return null;
  const fin=con[con.length-1], menos=n=>{const x=new Date(fin+'T00:00:00Z'); x.setUTCDate(x.getUTCDate()-n); return x.toISOString().slice(0,10);};
  const all=Object.keys(FRD.T).filter(d=>d>=menos(13)&&d<=fin).sort();
  return {fin, ini:menos(13), corte:menos(6), dias:all}; }
function fraRider(r,v){ const s={n:0,t:0,a:[0,0],b:[0,0]}; for(const d of v.dias){ const x=FRD.T[d][r]; if(!x) continue;
    s.t+=x[0]; s.n+=x[1]; const h=d>=v.corte?s.b:s.a; h[0]+=x[1]; h[1]+=x[0]; } return s; }
function fraPct(n,t){ return t?(100*n/t).toFixed(1).replace('.',',')+'%':'—'; }
function fraOpen(title,list,dates){
  let ov=document.getElementById('fraOv');
  if(!ov){ov=document.createElement('div');ov.id='fraOv';ov.className='avhd-ov';
    ov.innerHTML='<div class="avhd-box"><div class="avhd-hd"><b id="fraT"></b><span id="fraS"></span><button id="fraX">Cerrar</button></div><div class="avhd-bd"><table><thead><tr><th class="l">Rider ID</th><th class="r">Pedidos &lt;3 min</th><th class="r" title="Pedidos con menos de 3 min sobre todos los entregados por el rider, en cualquier restaurante">Últimas 2 semanas (&lt;3 min / entregados)</th><th class="r">%</th><th class="r" title="% de los 7 días anteriores → % de los últimos 7 días">Tendencia</th><th class="l">Nº de pedido (fecha · mm:ss)</th></tr></thead><tbody id="fraB"></tbody></table></div></div>';
    document.body.appendChild(ov);
    ov.querySelector('.avhd-box').style.maxWidth='1050px';
    ov.addEventListener('click',e=>{if(e.target===ov||e.target.id==='fraX')ov.classList.remove('on');});
    document.addEventListener('keydown',e=>{if(e.key==='Escape')ov.classList.remove('on');});}
  const by={}; for(const p of list){ (by[p[0]]||(by[p[0]]=[])).push(p); }
  const rows=Object.entries(by).sort((a,b)=>b[1].length-a[1].length);
  const dm=d=>d.slice(8)+'/'+d.slice(5,7), ms=s=>Math.floor(s/60)+':'+String(s%60).padStart(2,'0');
  const con=[...new Set(dates.filter(d=>(FRD.D||{})[d]))].sort();
  const v=fraVentana(dates);
  const hist=r=>{ if(!v) return '<td class="r muted">—</td><td class="r muted">—</td><td class="r muted">—</td>';
    const x=fraRider(r,v); let tr='—';
    if(x.a[1]&&x.b[1]){ const dif=100*(x.b[0]/x.b[1]-x.a[0]/x.a[1]); tr=fraPct(x.a[0],x.a[1])+' → '+fraPct(x.b[0],x.b[1])+(dif>0.05?' ▲':dif<-0.05?' ▼':' ='); }
    return `<td class="r">${x.n} / ${x.t}</td><td class="r"><b>${fraPct(x.n,x.t)}</b></td><td class="r">${tr}</td>`; };
  document.getElementById('fraT').textContent=title;
  document.getElementById('fraS').textContent=list.length+' pedidos · '+rows.length+' riders'+(con.length?' · datos de '+(con.length===1?dm(con[0]):con.length+' días ('+dm(con[0])+' a '+dm(con[con.length-1])+')'):'')+(v?' · 2 semanas '+dm(v.ini)+'–'+dm(v.fin)+': '+v.dias.length+' de 14 días cargados':'');
  document.getElementById('fraB').innerHTML=rows.length?rows.map(([r,L])=>`<tr><td class="l">${String((FRD.R||[])[r]||r).replace(/</g,'&lt;')}</td><td class="r"><b>${L.length}</b></td>${hist(r)}<td class="l n">${L.map(p=>(p[1]||'—')+' ('+dm(p[3])+' · '+ms(p[2])+')').join(', ')}</td></tr>`).join(''):'<tr><td class="l muted" colspan="6">Ningún pedido por debajo de 3 min.</td></tr>';
  ov.classList.add('on');
}
"""

COL = ("  {k:'fra', l:'Fraude', tip:'Pedidos entregados con menos de 3 min entre En camino y Entregado. Pulsa la cifra para ver "
       "cada rider y sus pedidos. «—» = sin dato cargado en las fechas elegidas.', sort:'fra'},\n")

PARCHES = [
    ("  {k:'pri',", COL, 'antes'),
    (" _pin:pinList(String(a.code),a._d||[]), pin:null,", " _fra:fraList(String(a.code),a._d||[]), _fd:[...(a._d||[])], fra:null,", 'despues'),
    ("r.pin=pinMean(r._pin); }", " for(const r of out){ r.fra=r._fra?r._fra.length:null; }", 'despues'),
    ("${pinFmt(r.pin)}</td>`:`<td class=\"muted\">—</td>`)+",
     "\n      (r._fra?`<td class=\"fra${r.fra?' hi':''}\" data-c=\"${r.code}\" title=\"pulsa para ver cada rider\">${r.fra}</td>`:`<td class=\"muted\">—</td>`)+", 'despues'),
    ("${pinFmt(pinMean(out.flatMap(r=>r._pin||[])))}</td>",
     "<td class=\"fra\" id=\"fraTot\">${out.some(r=>r._fra)?out.reduce((s,r)=>s+(r._fra?r._fra.length:0),0):'—'}</td>", 'despues'),
    ("  tb.querySelectorAll('td.pin').forEach(",
     "  tb.querySelectorAll('td.fra').forEach(td=>td.onclick=()=>{const r=out.find(x=>String(x.code)===td.dataset.c); if(r&&r._fra) fraOpen(r.name+' · En camino → Entregado < 3 min',r._fra,r._fd);});\n", 'antes'),
    ("  {const fp=document.getElementById('pinTot');",
     "  {const ff=document.getElementById('fraTot'); if(ff) ff.onclick=()=>fraOpen('Todos los restaurantes del filtro · En camino → Entregado < 3 min',out.flatMap(r=>r._fra||[]),out.flatMap(r=>r._fd||[]));}\n", 'antes'),
]


def _frd(doc):
    m = re.search(r'const FRD\s*=\s*', doc)
    v, e = json.JSONDecoder().raw_decode(doc[m.end():])
    return v, m.end(), m.end() + e


def instala(doc):
    if MARCA in doc:
        if '/*FRAUDE_V2*/' not in doc:   # sustituye la ventana emergente anterior
            doc = doc.replace('  #fraOv .avhd-box{max-width:680px}\n', '')
            i = doc.index(MARCA); j = doc.index('/*__AVHD__*/')
            doc = doc[:i] + JS + '\n' + doc[j:]
        return doc
    for ancla, txt, pos in PARCHES:
        if doc.count(ancla) != 1:
            sys.exit(f'mushdrink_fraude: ancla no encontrada o repetida: {ancla[:60]}')
        doc = doc.replace(ancla, (txt + ancla) if pos == 'antes' else (ancla + txt))
    # la fila de totales no tenía la celda de «Clúster» y quedaba desplazada una columna
    doc = re.sub(r'(`<td class="l"></td>`\+\s*`<td class="l"></td>`\+)(\s*`<td class="avhd" id="avhdTot">)',
                 lambda m: m.group(1) + '\n    `<td class="l"></td>`+' + m.group(2), doc, count=1)
    doc = doc.replace('</style>', CSS + '</style>', 1)
    i = doc.index('/*__AVHD__*/')
    return doc[:i] + 'const FRD = {"R":[],"D":{}};\n' + JS + '\n' + doc[i:]


def fraude_directo(docs, D, w):
    """Añade a FRD el día D. w = pedidos entregados del día (salida de mushdrink_dia.prep: rep en segundos)."""
    docs[3] = instala(docs[3])
    v, a, b = _frd(docs[3])
    RI = {r: i for i, r in enumerate(v['R'])}
    x = w[w.Repartidor.notna() & w.T_Camino.notna() & (w.rep < SEG)]
    out = {}
    for _, o in x.iterrows():
        r = o.Repartidor
        if r not in RI:
            RI[r] = len(v['R']); v['R'].append(r)
        out.setdefault(str(int(o.rc)), []).extend([RI[r], int(o.id) if o.id == o.id else 0, int(round(o.rep))])
    v['D'][D] = out
    tot = {}
    for r, y in w[w.Repartidor.notna()].groupby('Repartidor'):
        if r not in RI:
            RI[r] = len(v['R']); v['R'].append(r)
        tot[str(RI[r])] = [len(y), int((y.T_Camino.notna() & (y.rep < SEG)).sum())]
    v.setdefault('T', {})[D] = tot
    docs[3] = docs[3][:a] + J(v) + docs[3][b:]
    return len(x)


def main():
    import pandas as pd
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from mushdrink_dia import lee_raw_data, prep
    p, D, csv = sys.argv[1:4]
    raw = lee_raw_data(csv)
    t0 = pd.Timestamp(D) + pd.Timedelta(hours=7)
    raw = raw[(raw.t_cre >= t0) & (raw.t_cre < t0 + pd.Timedelta(days=1))]
    w = prep(raw[raw.Estado.isin(['Entregado', 'No Localizable'])])
    if not len(w):
        sys.exit(f'Sin pedidos entregados para {D}.')
    h = open(p, encoding='utf-8').read()
    i0 = h.index('const DOCS=') + len('const DOCS=')
    docs, e0 = json.JSONDecoder().raw_decode(h[i0:])
    n = fraude_directo(docs, D, w)
    body = "[" + ",\n".join(json.dumps(x, ensure_ascii=False).replace("</", "<\\/") for x in docs) + "]"
    open(p, 'w', encoding='utf-8').write(h[:i0] + body + h[i0 + e0:])
    print(f'mushdrink_fraude: {D} · {n} pedidos con menos de 3 min')


if __name__ == '__main__':
    main()
