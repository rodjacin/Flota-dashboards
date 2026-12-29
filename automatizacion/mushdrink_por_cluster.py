#!/usr/bin/env python3
"""
MushDrink · pestaña «Por cluster» (sección Restaurantes): impacto del stacking en los pedidos >45 min.

La pestaña no guarda datos: lee en el navegador los de «Operativa restaurantes» (AVHD, PINR, CLUSTER_MAP),
así que se actualiza sola con cada carga diaria. Instalador idempotente:
    python3 automatizacion/mushdrink_por_cluster.py [mushdrink/index.html]
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MARCA = '<!-- POR_CLUSTER -->'
TAB = 'Por cluster'

DOC = MARCA + r"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Por cluster</title>
<style>
*{box-sizing:border-box} body{margin:0;background:#F6F7F9;color:#14171F;font-family:Inter,-apple-system,Segoe UI,Roboto,Arial,sans-serif;font-size:14px}
.wrap{max-width:1100px;margin:0 auto;padding:18px 16px 40px;display:flex;flex-direction:column;gap:14px}
h1{font-size:19px;margin:0} .sub{color:#4B5563;font-size:12.5px;margin-top:4px;line-height:1.5}
.card{background:#fff;border:1px solid #E4E7EC;border-radius:12px;padding:14px 16px;overflow-x:auto}
.filters{display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end}
label{display:flex;flex-direction:column;gap:5px;font-size:10.5px;letter-spacing:.07em;text-transform:uppercase;color:#6B7280;font-weight:600}
select,input,button{font:inherit;font-size:13px;border:1px solid #E4E7EC;border-radius:8px;padding:6px 9px;background:#fff;color:#14171F;height:34px;max-width:260px}
button{cursor:pointer}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th{background:#F0F2F5;color:#6B7280;font-size:10.5px;text-transform:uppercase;padding:8px;text-align:right;vertical-align:bottom}
td{padding:9px 8px;border-top:1px solid #EEF0F3;text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left}
tr.tot td{font-weight:700;background:#F8F9FB}
td.key{font-weight:700} td.best{color:#05603A;background:#D1FADF} td.worst{color:#B42318;background:#FEE4E2}
</style></head><body><div class="wrap">
<div><h1>Por cluster · Stacking y pedidos &gt;45 min</h1>
<div class="sub">Stacking = pedidos del mismo rider y restaurante aceptados en menos de 3 min desde el primero. Pedido &gt;45 min = desde la solicitud del cliente hasta la entrega.</div></div>
<div class="card filters">
<label>Clúster<select id="fC"></select></label>
<label>Restaurante<select id="fR"></select></label>
<label>Día de la semana<select id="fW"></select></label>
<label>Turno<select id="fT"><option value="">Todos</option><option value="d">Comida (07:00–18:29)</option><option value="n">Cena (18:30–06:59)</option></select></label>
<label>Desde<input type="date" id="fA"></label><label>Hasta<input type="date" id="fB"></label>
<button id="fX">Limpiar</button>
</div>
<div class="card"><table><thead><tr><th>Stacking</th><th>Pedidos</th><th>% de los pedidos</th><th>Pedidos &gt;45</th><th>% &gt;45 dentro de su stacking</th><th>% sobre el total de &gt;45</th><th>Tiempo medio de pedido</th></tr></thead><tbody id="tb"></tbody></table></div>
<div class="sub" id="nota"></div>
</div>
<script>
(function(){
const $=id=>document.getElementById(id);
let docs=null; try{docs=window.parent.MD_DOCS;}catch(e){}
const src=(docs||[]).find(d=>!d.startsWith('<!-- POR_CLUSTER -->')&&d.includes('id="avhd-data"')&&d.includes('PINR'));
if(!src){$('tb').innerHTML='<tr><td colspan="7">No se han podido leer los datos del panel.</td></tr>';return;}
const END='<\/scr'+'ipt>';
function grabId(id){const m=new RegExp('<script[^>]*id="'+id+'"[^>]*>').exec(src); if(!m)return null; const a=m.index+m[0].length; return JSON.parse(src.slice(a,src.indexOf(END,a)));}
function grab(name){
  const x=grabId('__d_'+name); if(x)return x;
  const m=new RegExp('(?:const|let|var)\\s+'+name+'\\s*=\\s*(?=\\{)').exec(src); if(!m)return null;
  const a=m.index+m[0].length; let d=0,q=false,i=a;
  for(;i<src.length;i++){const c=src[i]; if(q){if(c==='\\')i++; else if(c==='"')q=false;} else if(c==='"')q=true; else if(c==='{'||c==='[')d++; else if(c==='}'||c===']'){if(--d===0)break;}}
  return JSON.parse(src.slice(a,i+1));
}
const AV=grabId('avhd-data'), P=grab('PINR'), DS=grab('DS');
const CL={}; const cm=/CLUSTER_MAP\s*=\s*\{([^}]*)\}/.exec(src);
if(cm) for(const m of cm[1].matchAll(/(\d+)\s*:\s*(\d+)/g)) CL[m[1]]=+m[2];
const NAME={}; (DS&&DS.restaurants||[]).forEach(r=>NAME[r.code]=r.name);

// grupos: [fecha, díaSemana, código, turno, tamaño, >45, Σ segundos]
const G=[]; let sin=0; const DATES=[];
for(const date of Object.keys(P.D).sort()){
  if((P.F||{})[date]!==5||!AV[date])continue; DATES.push(date);
  const dow=(new Date(date+'T12:00:00').getDay()+6)%7;
  for(const code in AV[date]){
    const ped=new Map(); AV[date][code].forEach(o=>ped.set(o[0],o));
    const x=(P.D[date]||{})[code]||[]; const byR={}; let n=0;
    for(let i=0;i+5<=x.length;i+=5){const o=ped.get(x[i+2]); if(!o)continue; n++; (byR[x[i]]||(byR[x[i]]=[])).push([x[i+3],o[5],o[1]]);}
    sin+=AV[date][code].length-n;
    for(const r in byR){
      const L=byR[r].sort((a,b)=>a[0]-b[0]); let g=[];
      const cierra=()=>{if(!g.length)return; const hm=g[0][2].slice(11,16); const t=(hm>='07:00'&&hm<'18:30')?'d':'n';
        G.push([date,dow,code,t,Math.min(g.length,4),g.filter(p=>p[1]>2700).length,g.reduce((s,p)=>s+p[1],0),g.length]); g=[];};
      L.forEach(p=>{if(g.length&&p[0]-g[0][0]>=180)cierra(); g.push(p);}); cierra();
    }
  }
}

const opt=(v,t)=>{const o=document.createElement('option');o.value=v;o.textContent=t;return o;};
const codes=[...new Set(G.map(g=>g[2]))];
$('fC').append(opt('','Todos'),...[...new Set(codes.map(c=>CL[c]).filter(Boolean))].sort().map(c=>opt(c,'Clúster '+c)),opt('0','Sin clúster'));
$('fW').append(opt('','Todos'),...['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'].map((d,i)=>opt(i,d)));
function fillR(){const c=$('fC').value,cur=$('fR').value;
  const L=codes.filter(k=>c===''||String(CL[k]||0)===c).sort((a,b)=>(NAME[a]||a).localeCompare(NAME[b]||b,'es'));
  $('fR').replaceChildren(opt('','Todos'),...L.map(k=>opt(k,(NAME[k]||'')+' · '+k))); if(L.includes(cur))$('fR').value=cur;}
const nf=n=>n.toLocaleString('es-ES'), pc=(a,b)=>b?(100*a/b).toFixed(1).replace('.',',')+' %':'—';
const mm=s=>Math.floor(s/60)+':'+String(Math.round(s%60)%60).padStart(2,'0');
function render(){
  const c=$('fC').value,r=$('fR').value,w=$('fW').value,t=$('fT').value,a=$('fA').value,b=$('fB').value;
  const S=[1,2,3,4].map(()=>({n:0,l:0,s:0}));
  for(const g of G){
    if((a&&g[0]<a)||(b&&g[0]>b)||(w!==''&&g[1]!==+w)||(r&&g[2]!==r)||(c!==''&&String(CL[g[2]]||0)!==c)||(t&&g[3]!==t))continue;
    const k=S[g[4]-1]; k.n+=g[7]; k.l+=g[5]; k.s+=g[6];
  }
  const T=S.reduce((x,k)=>({n:x.n+k.n,l:x.l+k.l,s:x.s+k.s}),{n:0,l:0,s:0});
  const rates=S.filter(k=>k.n>=30).map(k=>k.l/k.n), mn=Math.min(...rates), mx=Math.max(...rates);
  const row=(label,k,cls)=>{const q=k.n?k.l/k.n:0; const mark=cls!=='tot'&&k.n>=30&&rates.length>1&&mn!==mx?(q===mn?' best':q===mx?' worst':''):'';
    return `<tr class="${cls||''}"><td>${label}</td><td>${nf(k.n)}</td><td>${pc(k.n,T.n)}</td><td>${nf(k.l)}</td><td class="key${mark}">${pc(k.l,k.n)}</td><td class="key">${pc(k.l,T.l)}</td><td>${k.n?mm(k.s/k.n):'—'}</td></tr>`;};
  $('tb').innerHTML=S.map((k,i)=>row(['Stacking de 1','Stacking de 2','Stacking de 3','Stacking de 4 o más'][i],k)).join('')+row('Total',T,'tot');
}
if(DATES.length){$('fA').min=$('fB').min=DATES[0];$('fA').max=$('fB').max=DATES[DATES.length-1];}
const f=s=>s.split('-').reverse().join('/');
$('nota').innerHTML=`Datos del ${f(DATES[0]||'')} al ${f(DATES[DATES.length-1]||'')} (días con rider y hora de aceptación). ${nf(sin)} pedidos sin esos datos quedan fuera.<br>Para comparar eficiencia mira «% &gt;45 dentro de su stacking»: el «% sobre el total» depende también de cuántos pedidos hay de cada tipo. Verde/rojo: mejor y peor (mínimo 30 pedidos). Los stackings grandes se dan más en horas punta, así que filtra por turno y día antes de sacar conclusiones.`;
$('fC').onchange=()=>{fillR();render();};
['fR','fW','fT','fA','fB'].forEach(i=>$(i).onchange=render);
$('fX').onclick=()=>{['fC','fR','fW','fT','fA','fB'].forEach(i=>$(i).value='');fillR();render();};
fillR();render();
})();
</script></body></html>"""


def instalar(p, doc, marca, tab):
    """Añade (o sustituye) la pestaña y la mete en la sección Restaurantes."""
    h = open(p, encoding='utf-8').read()
    i0 = h.index('const DOCS=') + len('const DOCS=')
    docs, e0 = json.JSONDecoder().raw_decode(h[i0:])
    k = next((i for i, d in enumerate(docs) if d.startswith(marca)), None)
    nuevo = k is None
    if nuevo:
        docs.append(doc); k = len(docs) - 1
    else:
        docs[k] = doc
    body = json.dumps(docs, ensure_ascii=False).replace('</', '<\\/')
    partes = [h[:i0], h[i0 + e0:]]
    if nuevo:
        j = partes[0].index('</div>', partes[0].index('<div class="tabs">'))
        partes[0] = partes[0][:j] + f'<button class="tab" data-i="{k}">{tab}</button>' + partes[0][j:]
    sec = re.compile(r"(\{k:'rest',n:'Restaurantes',t:\[)([^\]]*)(\])")
    hecho = False
    for n, t in enumerate(partes):
        m = sec.search(t)
        if m:
            hecho = True
            if f"'{tab}'" not in m.group(2):
                partes[n] = t[:m.end(2)] + f",'{tab}'" + t[m.end(2):]
    if not hecho:
        print('AVISO: no se encontró la sección Restaurantes; la pestaña sale en «Otros»')
    open(p, 'w', encoding='utf-8').write(partes[0] + body + partes[1])
    print(f'pestaña «{tab}»: doc {k}')


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'mushdrink', 'index.html')
    instalar(p, DOC, MARCA, TAB)


if __name__ == '__main__':
    main()
