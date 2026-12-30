#!/usr/bin/env python3
"""
MushDrink · columna «PIN» en «Operativa restaurantes» (docs[3]).

PIN = tiempo medio entre que se genera el PIN de recogida y el rider lo introduce para marcar el pedido En camino
(«T. Comprobación de recogida» del export de Torre de Control). Los datos por pedido ya se guardan en la pestaña
«Agrupación de pedidos» (variable PIN, con los riders de STK; ver mushdrink_stacking.pin_set). Este script:
  1. copia esos datos a «Operativa restaurantes» como variable PINR = {R: [riders], D: {fecha: {código: [rider, seg, …]}}};
  2. la primera vez, añade la columna, el total y la ventana emergente por rider (idempotente).
Se ejecuta en cada actualización diaria (mushdrink_dia.py) y se puede lanzar suelto:
    python3 automatizacion/mushdrink_pin_operativa.py [mushdrink/index.html]
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
J = lambda v: json.dumps(v, ensure_ascii=False, separators=(',', ':'))
MARCA = '/*__PIN_OPERATIVA__*/'

CSS = """
  td.pin{cursor:pointer;text-decoration:underline dotted;text-underline-offset:3px}
  td.pin:hover{color:var(--accent)}
  #pinOv .avhd-box{max-width:620px}
  #pinOv td.r{text-align:right;font-variant-numeric:tabular-nums}
"""

JS = MARCA + r"""/*PIN_OPERATIVA_V3*/
const PIN_MAX=3600;   // más de 60 min se considera error de registro y no entra en la media
// entradas: [rider, segundosPIN, nºpedido|null, Aceptado s|null, En camino s|null] (días antiguos: solo 2 campos)
function pinList(code,dates){ const out=[]; for(const d of dates){ const x=((PINR.D||{})[d]||{})[code]; if(!x) continue;
  const st=((PINR.F||{})[d]===5)?5:2;
  for(let i=0;i+st<=x.length;i+=st) out.push(st===5?[x[i],x[i+1],x[i+2]||null,x[i+3],x[i+4]]:[x[i],x[i+1],null,null,null]); }
  return out; }
function pinHora(s){ if(s==null||!isFinite(s)) return '—'; const t=(s+7*3600)%86400; return String(Math.floor(t/3600)).padStart(2,'0')+':'+String(Math.floor(t%3600/60)).padStart(2,'0'); }
function pinOk(list){ return list.filter(p=>p[1]!=null&&p[1]<=PIN_MAX); }
function pinRider(i){ return ((PINR.R||[])[i]||('#'+i)).replace(/\s*mush?drink\s*$/i,'').replace(/\s*musdrink\s*$/i,''); }
function pinMean(list){ const v=pinOk(list); return v.length?v.reduce((s,p)=>s+p[1],0)/v.length:null; }
function pinMed(arr){ if(!arr.length) return null; const v=arr.slice().sort((a,b)=>a-b); const m=v.length>>1; return v.length%2?v[m]:(v[m-1]+v[m])/2; }
function pinFmt(s){ if(s==null||!isFinite(s)) return '—'; s=Math.round(s); return Math.floor(s/60)+':'+String(s%60).padStart(2,'0'); }
function pinOpen(title,list){
  let ov=document.getElementById('pinOv');
  if(!ov){ov=document.createElement('div');ov.id='pinOv';ov.className='avhd-ov';
    ov.innerHTML='<div class="avhd-box"><div class="avhd-hd"><b id="pinT"></b><span id="pinS"></span><button id="pinX">Cerrar</button></div><div class="avhd-bd"><table><thead><tr><th class="l">Rider</th><th class="r">Pedidos</th><th class="r">PIN medio</th><th class="r">Mediana</th><th class="r">Máximo</th></tr></thead><tbody id="pinB"></tbody></table></div></div>';
    document.body.appendChild(ov);
    ov.querySelector('.avhd-box').style.maxWidth='760px';
    ov.addEventListener('click',e=>{if(e.target===ov||e.target.id==='pinX')ov.classList.remove('on');});
    document.addEventListener('keydown',e=>{if(e.key==='Escape')ov.classList.remove('on');});}
  const ok=pinOk(list), fuera=list.length-ok.length;
  const conDetalle=ok.filter(p=>p[2]!=null&&p[3]!=null);
  document.getElementById('pinT').textContent=title;
  document.getElementById('pinS').textContent=ok.length+' pedidos · media '+pinFmt(pinMean(list))+' · mediana '+pinFmt(pinMed(ok.map(p=>p[1])))+(fuera?' · '+fuera+' fuera de la media (>60 min)':'');
  const head=document.querySelector('#pinOv thead tr');
  if(conDetalle.length){
    // grupos de stacking por rider: pedidos aceptados a <3 min del primero del grupo
    const byR={}; conDetalle.forEach(p=>{(byR[p[0]]||(byR[p[0]]=[])).push(p);});
    const ult=new Map();   // pedido -> [En camino del último del grupo, tamaño del grupo, En camino (hora del PIN) del 1º del grupo]
    Object.values(byR).forEach(L=>{ L.sort((a,b)=>a[3]-b[3]); let g=[];
      const cierra=()=>{ if(!g.length)return; const o=Math.max(...g.map(p=>p[4]||0)); const f=g[0][4]||null; g.forEach(p=>ult.set(p,[o,g.length,f])); g=[]; };
      L.forEach(p=>{ if(g.length&&p[3]-g[0][3]>=180) cierra(); g.push(p); }); cierra(); });
    head.innerHTML='<th class="l">Rider</th><th class="l">Nº pedido</th><th class="r">PIN</th><th class="r">Hora del PIN</th><th class="r">En camino último stacking</th><th class="r" title="Tiempo entre la hora del PIN del primer pedido del grupo de stacking y el En camino del último">PIN 1º → último</th>';
    const rows=[...conDetalle].sort((a,b)=>(a[4]||0)-(b[4]||0));
    document.getElementById('pinB').innerHTML=rows.map(p=>{const u=ult.get(p)||[null,1,null];
      const dl=(u[1]>1&&u[2]&&u[0]>=u[2])?pinFmt(u[0]-u[2]):null;
      return `<tr><td class="l">${pinRider(p[0])}</td><td class="l">${p[2]??'—'}</td><td class="r"><b>${pinFmt(p[1])}</b></td><td class="r">${pinHora(p[4])}</td><td class="r">${u[1]>1?'<b>'+pinHora(u[0])+'</b> ('+u[1]+' ped.)':'—'}</td><td class="r">${dl?'<b>'+dl+'</b>':'—'}</td></tr>`;
    }).join('')||'<tr><td class="l muted" colspan="6">Sin datos de PIN para este filtro.</td></tr>';
  } else {
    const by={}; for(const [r,s] of ok){ (by[r]||(by[r]=[])).push(s); }
    const rows=Object.entries(by).map(([r,v])=>({r:pinRider(r),n:v.length,m:v.reduce((a,b)=>a+b,0)/v.length,md:pinMed(v),mx:Math.max(...v)})).sort((a,b)=>b.m-a.m);
    head.innerHTML='<th class="l">Rider</th><th class="r">Pedidos</th><th class="r">PIN medio</th><th class="r">Mediana</th><th class="r">Máximo</th>';
    document.getElementById('pinB').innerHTML=rows.length?rows.map(x=>`<tr><td class="l">${x.r}</td><td class="r">${x.n}</td><td class="r"><b>${pinFmt(x.m)}</b></td><td class="r">${pinFmt(x.md)}</td><td class="r">${pinFmt(x.mx)}</td></tr>`).join(''):'<tr><td class="l muted" colspan="5">Sin datos de PIN para este filtro.</td></tr>';
  }
  ov.classList.add('on');
}
"""

COL = ("  {k:'pin', l:'PIN', tip:'Tiempo medio, mm:ss, entre que se genera el PIN de recogida y el rider lo introduce para marcar el pedido "
       "En camino («T. Comprobación de recogida» de Torre de Control). Pulsa la cifra para ver el tiempo medio de cada rider. "
       "No cuentan registros de más de 60 min. Solo hay dato en los días cargados con el export de Torre de Control.', sort:'pin'},\n")

PARCHES = [
    # (ancla, texto a insertar, posición: 'antes' | 'despues')
    ("  {k:'rep',  l:'T. medio reparto'", COL, 'antes'),
    ("_av:avhdList([[String(a.code),a._d||[]]]), avhd:null,", " _pin:pinList(String(a.code),a._d||[]), pin:null,", 'despues'),
    ("r.acam=acamMean(r._av); }", " for(const r of out){ r.pin=pinMean(r._pin); }", 'despues'),
    ("${acamPct(r._av)}</td>`:`<td class=\"muted\">—</td>`)+",
     "\n      (r._pin&&r._pin.length?`<td class=\"pin${r.pin>60?' hi':''}\" data-c=\"${r.code}\" title=\"${pinOk(r._pin).length} pedidos · pulsa para ver cada rider\">${pinFmt(r.pin)}</td>`:`<td class=\"muted\">—</td>`)+", 'despues'),
    ("${acamPct(out.flatMap(r=>r._av))}</td>",
     "<td class=\"pin\" id=\"pinTot\">${pinFmt(pinMean(out.flatMap(r=>r._pin||[])))}</td>", 'despues'),
    ("  tb.querySelectorAll('td.avhd').forEach(",
     "  tb.querySelectorAll('td.pin').forEach(td=>td.onclick=()=>{const r=out.find(x=>String(x.code)===td.dataset.c); if(r) pinOpen(r.name+' · PIN de recogida',r._pin);});\n", 'antes'),
    ("  {const ft=document.getElementById('avhdTot');",
     "  {const fp=document.getElementById('pinTot'); if(fp) fp.onclick=()=>pinOpen('Todos los restaurantes del filtro · PIN de recogida',out.flatMap(r=>r._pin||[]));}\n", 'antes'),
]


def datos(docs):
    d = docs[14]
    def get(name):
        m = re.search(r'(?:const|let|var)\s+' + name + r'\s*=\s*', d)
        return json.JSONDecoder().raw_decode(d[m.end():])[0] if m else None
    stk, pin = get('STK') or {'riders': []}, get('PIN') or {'dates': [], 'D': {}}
    return {'R': stk['riders'], 'dates': pin['dates'], 'D': pin['D'], 'F': pin.get('F', {})}


def pin_directo(docs, D, w):
    """PIN del día D calculado directamente del raw (columna «T. COMPROBACIÓN DE RECOGIDA»), sin la pestaña de
    Agrupación/Stacking (doc 14, ya eliminada). Actualiza PINR en docs[3]: R (riders), D[fecha], F[fecha]=5 y dates.
    Formato por pedido (5 campos): rider, segundos de PIN, nº de pedido, Aceptado y En camino (s desde las 07:00)."""
    import pandas as pd
    if 'T_Comprob' not in w.columns or w.T_Comprob.notna().sum() == 0:
        return 0
    d = docs[3]
    m = re.search(r'const PINR\s*=\s*', d)
    if not m:
        return 0
    v, e = json.JSONDecoder().raw_decode(d[m.end():])
    RI = {r: i for i, r in enumerate(v.get('R', []))}
    x = w[w.Repartidor.notna() & w.T_Comprob.notna() & w.T_Acept.notna()]
    t0 = pd.Timestamp(D) + pd.Timedelta(hours=7)
    out = {}
    for c, y in x.groupby('rc'):
        L = []
        for _, o in y.iterrows():
            r = o.Repartidor
            if r not in RI:
                RI[r] = len(v['R']); v['R'].append(r)
            acc = o.t_cre + pd.to_timedelta(o.pac, unit='s')
            L += [RI[r], int(round(o.T_Comprob * 60)), int(o.id) if pd.notna(o.id) else 0,
                  int((acc - t0).total_seconds()), int((o.t_ong - t0).total_seconds()) if pd.notna(o.t_ong) else 0]
        out[str(int(c))] = L
    v['D'][D] = out
    v.setdefault('F', {})[D] = 5
    if D not in v['dates']:
        v['dates'].append(D); v['dates'].sort()
    docs[3] = d[:m.end()] + J(v) + d[m.end() + e:]
    return sum(len(L) // 5 for L in out.values())


def parchea(doc, pinr):
    if MARCA in doc and 'PIN_OPERATIVA_V3' not in doc:
        # migrar el JS antiguo al nuevo (pop-up por pedido con stacking)
        doc = re.sub(re.escape(MARCA) + r'.*?(?=/\*__AVHD__\*/)', lambda m: JS + '\n', doc, flags=re.S)
    if MARCA not in doc:
        for ancla, txt, pos in PARCHES:
            if doc.count(ancla) != 1:
                sys.exit(f'mushdrink_pin_operativa: ancla no encontrada o repetida: {ancla[:60]}')
            doc = doc.replace(ancla, (txt + ancla) if pos == 'antes' else (ancla + txt))
        doc = doc.replace('colspan="27" class="empty"', 'colspan="28" class="empty"')
        doc = doc.replace('</style>', CSS + '</style>', 1)
        i = doc.index('/*__AVHD__*/')
        doc = doc[:i] + 'const PINR = ' + J(pinr) + ';\n' + JS + '\n' + doc[i:]
        return doc, True
    m = re.search(r'const PINR\s*=\s*', doc)
    v, e = json.JSONDecoder().raw_decode(doc[m.end():])
    return doc[:m.end()] + J(pinr) + doc[m.end() + e:], False


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'mushdrink', 'index.html')
    h = open(p, encoding='utf-8').read()
    i0 = h.index('const DOCS=') + len('const DOCS=')
    docs, e0 = json.JSONDecoder().raw_decode(h[i0:])
    if len(docs) > 14 and docs[14] and 'const AGR' in docs[14]:
        pinr = datos(docs)
        docs[3], nuevo = parchea(docs[3], pinr)
    else:
        # sin pestaña de Agrupación/Stacking: PINR ya vive en docs[3] y lo actualiza pin_directo (mushdrink_dia.py)
        m = re.search(r'const PINR\s*=\s*', docs[3])
        if not m:
            sys.exit('mushdrink_pin_operativa: no hay doc 14 ni PINR en docs[3]')
        pinr, _ = json.JSONDecoder().raw_decode(docs[3][m.end():]); nuevo = False
    body = "[" + ",\n".join(json.dumps(x, ensure_ascii=False).replace("</", "<\\/") for x in docs) + "]"
    open(p, 'w', encoding='utf-8').write(h[:i0] + body + h[i0 + e0:])
    n = sum(len(L) // (5 if (pinr.get('F') or {}).get(f) == 5 else 2) for f, d in pinr['D'].items() for L in d.values())
    print(f"mushdrink_pin_operativa: {'columna añadida · ' if nuevo else ''}{n} pedidos con PIN en {len(pinr['dates'])} días "
          f"({', '.join(x[8:10] + '/' + x[5:7] for x in pinr['dates'])})")


if __name__ == '__main__':
    main()
