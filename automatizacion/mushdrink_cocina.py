#!/usr/bin/env python3
"""
MushDrink · pestaña «Cocina» (sección Restaurantes): Aviso desde HD, Aceptado → En camino con stacking de 1
y pedidos en los que «cocina retiene».

No guarda datos: lee en el navegador AVHD, AVSC y PINR de «Operativa restaurantes», así que se actualiza sola.
    python3 automatizacion/mushdrink_cocina.py [mushdrink/index.html]
"""
import os, sys
from mushdrink_por_cluster import instalar

HERE = os.path.dirname(os.path.abspath(__file__))
MARCA = '<!-- COCINA_RETIENE -->'
TAB = 'Cocina'

DOC = MARCA + r"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cocina</title>
<style>
*{box-sizing:border-box} body{margin:0;background:#F6F7F9;color:#14171F;font-family:Inter,-apple-system,Segoe UI,Roboto,Arial,sans-serif;font-size:14px}
.wrap{max-width:1300px;margin:0 auto;padding:18px 16px 40px;display:flex;flex-direction:column;gap:14px}
h1{font-size:19px;margin:0} .sub{color:#4B5563;font-size:12.5px;margin-top:4px;line-height:1.6}
.card{background:#fff;border:1px solid #E4E7EC;border-radius:12px;padding:14px 16px;overflow-x:auto}
.filters{display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end}
label{display:flex;flex-direction:column;gap:5px;font-size:10.5px;letter-spacing:.07em;text-transform:uppercase;color:#6B7280;font-weight:600}
select,input{font:inherit;font-size:13px;border:1px solid #E4E7EC;border-radius:8px;padding:6px 9px;background:#fff;color:#14171F;height:34px;max-width:300px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th{background:#F0F2F5;color:#6B7280;font-size:10.5px;text-transform:uppercase;padding:8px;text-align:right;vertical-align:bottom;cursor:pointer}
td{padding:8px;border-top:1px solid #EEF0F3;text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left} tr.tot td{font-weight:700;background:#F8F9FB} td.key{font-weight:700}
td.link{cursor:pointer;text-decoration:underline dotted;text-underline-offset:3px;color:#0B6F66}
#ov{position:fixed;inset:0;background:rgba(16,52,48,.45);display:none;align-items:center;justify-content:center;padding:12px;z-index:30}
#ov.on{display:flex} .box{background:#fff;border-radius:12px;max-width:760px;width:100%;max-height:92vh;display:flex;flex-direction:column}
.bh{display:flex;gap:10px;align-items:flex-start;justify-content:space-between;padding:14px 16px;border-bottom:1px solid #E4E7EC}
.bd{overflow:auto;padding:0 8px 8px} .bd th{cursor:default;position:sticky;top:0}
button{font:inherit;font-size:13px;border:1px solid #E4E7EC;border-radius:8px;padding:6px 10px;background:#fff;cursor:pointer}
</style></head><body><div class="wrap">
<div><h1>Cocina</h1><div class="sub">Aviso desde HD, tiempo Aceptado → En camino con un solo pedido y pedidos en los que cocina retiene.</div></div>
<div class="card filters">
<label>Buscar<input type="search" id="fQ" placeholder="Nombre o código" autocomplete="off"></label>
<label>Tipo<select id="fK"><option value="">Todos</option><option value="BK">BK</option><option value="PLK">PLK</option></select></label>
<label>Restaurante<select id="fR"></select></label>
<label>Desde<input type="date" id="fA"></label><label>Hasta<input type="date" id="fB"></label>
</div>
<div class="card"><table><thead><tr id="hd"></tr></thead><tbody id="tb"></tbody></table></div>
<div class="sub" id="nota"></div>
</div>
<div id="ov" role="dialog" aria-modal="true"><div class="box"><div class="bh"><div><b id="ovT"></b><div class="sub" id="ovS"></div></div><button id="ovX">Cerrar</button></div><div class="bd"><table id="ovTab"></table></div></div></div>
<script>
(function(){
const $=id=>document.getElementById(id);
let docs=null; try{docs=window.parent.MD_DOCS;}catch(e){}
const src=(docs||[]).find(d=>!d.startsWith('<!-- COCINA_RETIENE -->')&&d.includes('id="avhd-data"')&&d.includes('PINR'));
if(!src){$('nota').textContent='No se han podido leer los datos del panel.';return;}
const END='<\/scr'+'ipt>';
function grabId(id){const m=new RegExp('<script[^>]*id="'+id+'"[^>]*>').exec(src); if(!m)return null; const a=m.index+m[0].length; return JSON.parse(src.slice(a,src.indexOf(END,a)));}
function grab(name){
  const x=grabId('__d_'+name); if(x)return x;
  const m=new RegExp('(?:const|let|var)\\s+'+name+'\\s*=\\s*(?=\\{)').exec(src); if(!m)return null;
  const a=m.index+m[0].length; let d=0,q=false,i=a;
  for(;i<src.length;i++){const c=src[i]; if(q){if(c==='\\')i++; else if(c==='"')q=false;} else if(c==='"')q=true; else if(c==='{'||c==='[')d++; else if(c==='}'||c===']'){if(--d===0)break;}}
  return JSON.parse(src.slice(a,i+1));
}
const AV=grabId('avhd-data'), P=grab('PINR'), SC=grab('AVSC')||{}, DS=grab('DS');
const NAME={}; (DS&&DS.restaurants||[]).forEach(r=>NAME[r.code]=r.name);
const DATES=Object.keys(P.D).filter(d=>(P.F||{})[d]===5&&AV[d]).sort();
const last=DATES[DATES.length-1];

const cache={};
// por fecha y restaurante: [pedidos, >45, ΣHD s, nHD, ΣAcept→En camino s (stacking 1), n, >45 esperando rider, cocina retiene]
function dia(date){
  if(cache[date])return cache[date];
  const base=Date.parse(date+'T07:00:00Z')/1000, out={};
  for(const code in AV[date]){
    const L=AV[date][code], sc=new Set((SC[date]||{})[code]||[]), r=[L.length,0,0,0,0,0,0,0,[],[]];   // 8: avisos HD, 9: stacking 1
    const x=(P.D[date]||{})[code]||[], pin=new Map();
    for(let i=0;i+5<=x.length;i+=5) pin.set(x[i+2],[x[i],x[i+1],x[i+3],x[i+4]]);
    const O=[], byR={};
    L.forEach((o,i)=>{
      if(o[5]>2700)r[1]++;
      if(!sc.has(i)&&o[3]>360){r[2]+=o[3];r[3]++;r[8].push([o[0],date,o[1].slice(11),o[2].slice(11),o[3],code]);}   // mismo criterio que «Aviso desde HD»
      const p=pin.get(o[0]); if(!p)return;
      (byR[p[0]]||(byR[p[0]]=[])).push([p[2],o[4],o[0],Date.parse(o[2].replace(' ','T')+'Z')/1000-base+o[6]-p[1]]);
      if(!o[4])return;
      const cre=Date.parse(o[2].replace(' ','T')+'Z')/1000-base, pend=o[6]-p[1], acc=cre+pend;
      O.push({acc,arr:acc+o[4][0],out:p[3],cre,tp:o[5],pend});
    });
    for(const k in byR){                                        // stacking de 1
      const l=byR[k].sort((a,b)=>a[0]-b[0]); let g=[];
      const cierra=()=>{if(g.length===1&&g[0][1]){const s=g[0][1][0]+g[0][1][1]; if(s<=7200){r[4]+=s;r[5]++;r[9].push([g[0][2],date,g[0][3],g[0][1][0],g[0][1][1],code]);}} g=[];};
      l.forEach(p=>{if(g.length&&p[0]-g[0][0]>=180)cierra(); g.push(p);}); cierra();
    }
    for(const o of O){                                          // cocina retiene
      if(!(o.tp>2700&&o.pend>360))continue; r[6]++;
      const at=o.cre+360; let h=0,k=0;
      for(const q of O) if(q.acc<=at&&q.out>at){h++; if(q.arr<=at-480)k++;}
      if(h&&2*k>=h)r[7]++;
    }
    out[code]=r;
  }
  return cache[date]=out;
}

const opt=(v,t)=>{const o=document.createElement('option');o.value=v;o.textContent=t;return o;};
const codes=[...new Set(DATES.flatMap(d=>Object.keys(AV[d])))].sort((a,b)=>String(NAME[a]||a).localeCompare(String(NAME[b]||b),'es'));
const norm=t=>String(t).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
function ok(c){                       // mismo criterio de tipo que «Operativa restaurantes»
  const nm=String(NAME[c]||'').toUpperCase().trim(), k=$('fK').value, q=norm($('fQ').value);
  if(k==='PLK'&&!nm.startsWith('PLK'))return false;
  if(k==='BK'&&nm.includes('PLK'))return false;
  return !q||norm(c+' '+(NAME[c]||'')).includes(q);
}
function fillR(){const cur=$('fR').value, L=codes.filter(ok);
  $('fR').replaceChildren(opt('','Todos'),...L.map(c=>opt(c,(NAME[c]||'')+' · '+c))); $('fR').value=L.includes(cur)?cur:'';}
$('fA').min=$('fB').min=DATES[0]; $('fA').max=$('fB').max=last; $('fA').value=$('fB').value=last;
const nf=n=>n.toLocaleString('es-ES'), f1=v=>v.toLocaleString('es-ES',{minimumFractionDigits:1,maximumFractionDigits:1});
const min=(s,n)=>n?f1(s/n/60)+' min':'—', pc=(a,b)=>b?f1(100*a/b)+' %':'—';
let sk=5,dir=-1;
const COLS=[
 ['Pedidos',r=>r[0],r=>nf(r[0])],
 ['Pedidos >45',r=>r[1],r=>nf(r[1])],
 ['Aviso desde HD',r=>r[3]?r[2]/r[3]:-1,r=>min(r[2],r[3])],
 ['Aceptado → En camino (stacking 1)',r=>r[5]?r[4]/r[5]:-1,r=>min(r[4],r[5])],
 ['>45 que esperaron rider >6 min',r=>r[6],r=>nf(r[6])],
 ['Cocina retiene (pedidos)',r=>r[7],r=>nf(r[7])],
 ['% cocina retiene',r=>r[6]?r[7]/r[6]:-1,r=>pc(r[7],r[6])]];
let VIEW=[];
const hms=s=>{s=((s%86400)+86400)%86400; return [s/3600,s%3600/60,s%60].map(v=>String(Math.floor(v)).padStart(2,'0')).join(':');};
const dur=s=>Math.floor(s/60)+':'+String(Math.round(s%60)).padStart(2,'0');
const dm=d=>d.slice(8)+'/'+d.slice(5,7);
const esc=v=>String(v).replace(/</g,'&lt;');
function abre(n,col){
  const [title,r]=VIEW[n], hd=col===2;
  const tot=x=>hd?x[4]:x[3]+x[4];
  const L=[...r[hd?8:9]].sort((a,b)=>tot(b)-tot(a)), many=new Set(L.map(x=>x[5])).size>1, MAX=500;
  $('ovT').textContent=(hd?'Aviso desde HD':'Aceptado → En camino (stacking 1)')+' · '+title;
  $('ovS').textContent=nf(L.length)+' pedidos · media '+(hd?min(r[2],r[3]):min(r[4],r[5]))+(L.length>MAX?' · se muestran los '+MAX+' más lentos':'')+' · tiempos en mm:ss';
  const heads=['Nº pedido','Fecha',...(many?['Restaurante']:[]),...(hd?['Confirmado','Solicitado HD','Tiempo']:['Aceptado','Aceptado → En tienda','En tienda → En camino','Total'])];
  $('ovTab').innerHTML='<tr>'+heads.map(h=>'<th>'+h+'</th>').join('')+'</tr>'+L.slice(0,MAX).map(x=>{
    const c=[x[0]??'—',dm(x[1]),...(many?[esc(NAME[x[5]]||x[5])]:[]),...(hd?[x[2],x[3],'<b>'+dur(x[4])+'</b>']:[hms(x[2]+25200),dur(x[3]),dur(x[4]),'<b>'+dur(x[3]+x[4])+'</b>'])];
    return '<tr>'+c.map(v=>'<td>'+v+'</td>').join('')+'</tr>';}).join('');
  $('ov').classList.add('on'); $('ovTab').parentNode.scrollTop=0;
}
$('tb').onclick=e=>{const td=e.target.closest('td.link'); if(td)abre(+td.dataset.n,+td.dataset.c);};
$('ov').onclick=e=>{if(e.target===$('ov')||e.target===$('ovX'))$('ov').classList.remove('on');};
document.addEventListener('keydown',e=>{if(e.key==='Escape')$('ov').classList.remove('on');});
function render(){
  const sel=$('fR').value,a=$('fA').value||DATES[0],b=$('fB').value||last;
  const agg={}, T=[0,0,0,0,0,0,0,0,[],[]];
  for(const d of DATES){ if(d<a||d>b)continue; const day=dia(d);
    for(const c in day){ if((sel&&c!==sel)||!ok(c))continue; const key=sel?d:c; const t=agg[key]||(agg[key]=[0,0,0,0,0,0,0,0,[],[]]);
      day[c].forEach((v,i)=>{ if(i<8){t[i]+=v;T[i]+=v;} else for(const x of v){t[i].push(x);T[i].push(x);} }); } }
  const rows=Object.entries(agg);
  const lab=k=>sel?k.split('-').reverse().join('/'):(NAME[k]||k);
  rows.sort((x,y)=>sk<0?(sel?x[0]:lab(x[0])).localeCompare(sel?y[0]:lab(y[0]),'es')*dir:(COLS[sk][1](x[1])-COLS[sk][1](y[1]))*dir);
  $('hd').innerHTML=`<th data-k="-1">${sel?'Fecha':'Restaurante'}</th>`+COLS.map((c,i)=>`<th data-k="${i}">${c[0]}${i===sk?(dir<0?' ▼':' ▲'):''}</th>`).join('');
  VIEW=[[sel?(NAME[sel]||sel):($('fQ').value||$('fK').value)?'Restaurantes filtrados':'Todos los restaurantes',T],...rows.map(([k,r])=>[sel?(NAME[sel]||sel)+' · '+lab(k):lab(k),r])];
  const tr=(label,r,cls,n)=>`<tr class="${cls||''}"><td>${label}</td>${COLS.map((c,i)=>{const link=(i===2&&r[3])||(i===3&&r[5]); return `<td class="${i>=5?'key':''}${link?' link':''}"${link?` data-n="${n}" data-c="${i}"`:''}>${c[2](r)}</td>`;}).join('')}</tr>`;
  $('tb').innerHTML=rows.length?tr('Total',T,'tot',0)+rows.map(([k,r],j)=>tr(String(lab(k)).replace(/</g,'&lt;'),r,'',j+1)).join(''):'<tr><td colspan="8">Sin datos en este filtro.</td></tr>';
  document.querySelectorAll('#hd th').forEach(th=>th.onclick=()=>{const k=+th.dataset.k; if(k===sk)dir=-dir; else{sk=k;dir=k<0?1:-1;} render();});
}
$('nota').innerHTML=`<b>Aviso desde HD:</b> igual que en «Operativa restaurantes»: media solo de los avisos de más de 6 min, sin los dados sin cupo libre.<br>
<b>Aceptado → En camino:</b> solo pedidos que el rider aceptó sueltos (sin otro en los 3 min).<br>
<b>Cocina retiene:</b> pedido >45 min que esperó rider más de 6 min y, a los 6 min de crearse, al menos la mitad de los pedidos aceptados y sin salir de ese restaurante tenían al rider en tienda 8 min o más. El porcentaje es sobre los que esperaron rider. Es una reconstrucción: no hay registro de pedido listo.<br>
Pulsa un tiempo subrayado para ver el detalle por pedido.<br>Datos desde el ${(DATES[0]||'').split('-').reverse().join('/')}.`;
['fR','fA','fB'].forEach(i=>$(i).onchange=render);
$('fK').onchange=()=>{fillR();render();};
$('fQ').oninput=()=>{fillR();render();};
fillR();
render();
})();
</script></body></html>"""

if __name__ == '__main__':
    instalar(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'mushdrink', 'index.html'), DOC, MARCA, TAB)
