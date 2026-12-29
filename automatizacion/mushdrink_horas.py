#!/usr/bin/env python3
"""
MushDrink · pestaña «Pedidos por hora» (sección Restaurantes): día de la semana × tramo de 1 h.

No guarda datos: lee en el navegador HTAVG de «Operativa restaurantes», así que se actualiza sola.
    python3 automatizacion/mushdrink_horas.py [mushdrink/index.html]
"""
import os, sys
from mushdrink_por_cluster import instalar

HERE = os.path.dirname(os.path.abspath(__file__))
MARCA = '<!-- PEDIDOS_POR_HORA_TABLA -->'
TAB = 'Pedidos por hora'

DOC = MARCA + r"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pedidos por hora</title>
<style>
*{box-sizing:border-box} body{margin:0;background:#F6F7F9;color:#14171F;font-family:Inter,-apple-system,Segoe UI,Roboto,Arial,sans-serif;font-size:14px}
.wrap{max-width:1600px;margin:0 auto;padding:18px 16px 40px;display:flex;flex-direction:column;gap:14px}
h1{font-size:19px;margin:0} .sub{color:#4B5563;font-size:12.5px;margin-top:4px;line-height:1.5}
.card{background:#fff;border:1px solid #E4E7EC;border-radius:12px;padding:14px 16px;overflow-x:auto}
.filters{display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end}
label{display:flex;flex-direction:column;gap:5px;font-size:10.5px;letter-spacing:.07em;text-transform:uppercase;color:#6B7280;font-weight:600}
select,input{font:inherit;font-size:13px;border:1px solid #E4E7EC;border-radius:8px;padding:6px 9px;background:#fff;color:#14171F;height:34px;max-width:300px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:12.5px}
th{background:#F0F2F5;color:#6B7280;font-size:10.5px;padding:7px 5px;text-align:right;white-space:nowrap}
td{padding:7px 5px;border-top:1px solid #EEF0F3;text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left;position:sticky;left:0;background:#fff;font-weight:600}
th:first-child{background:#F0F2F5}
tr.tot td,td.tt{font-weight:700;background:#F8F9FB} td.zero{background:#FEE4E2;color:#B42318;font-weight:700}
</style></head><body><div class="wrap">
<div><h1>Pedidos por hora</h1><div class="sub">Pedidos por hora en que el cliente confirma, según el día de la semana. Solo pedidos entregados (incluidos «no localizable»).</div></div>
<div class="card filters">
<label>Restaurante<select id="fR"></select></label>
<label>Desde<input type="date" id="fA"></label><label>Hasta<input type="date" id="fB"></label>
<label>Mostrar<select id="fM"><option value="t">Nº de pedidos</option><option value="m">Media por día</option><option value="z">% de días sin pedidos</option></select></label>
</div>
<div class="card"><table id="tab"></table></div>
<div class="sub" id="nota"></div>
</div>
<script>
(function(){
const $=id=>document.getElementById(id);
let docs=null; try{docs=window.parent.MD_DOCS;}catch(e){}
const src=(docs||[]).find(d=>!d.startsWith('<!-- PEDIDOS_POR_HORA_TABLA -->')&&d.includes('HTAVG')&&d.includes('avhd-data'));
const END='<\/scr'+'ipt>';
let HT=null;
if(src){
  let m=new RegExp('<script[^>]*id="__d_HTAVG"[^>]*>').exec(src);
  if(m){const a=m.index+m[0].length; HT=JSON.parse(src.slice(a,src.indexOf(END,a)));}
  else if((m=/(?:const|let|var)\s+HTAVG\s*=\s*(?=\{)/.exec(src))){
    const a=m.index+m[0].length; let d=0,q=false,i=a;
    for(;i<src.length;i++){const c=src[i]; if(q){if(c==='\\')i++; else if(c==='"')q=false;} else if(c==='"')q=true; else if(c==='{'||c==='[')d++; else if(c==='}'||c===']'){if(--d===0)break;}}
    HT=JSON.parse(src.slice(a,i+1));
  }
}
if(!HT){$('nota').textContent='No se han podido leer los datos del panel.';return;}
const H=HT.H, NAME=HT.names||{};
const dates=[...new Set(Object.values(H).flatMap(x=>Object.keys(x)))].sort();
const pos=h=>(h+17)%24;              // día operativo: empieza a las 07:00
const opt=(v,t)=>{const o=document.createElement('option');o.value=v;o.textContent=t;return o;};
$('fR').append(opt('','Todos'),...Object.keys(H).sort((a,b)=>String(NAME[a]||a).localeCompare(String(NAME[b]||b),'es')).map(c=>opt(c,(NAME[c]||'')+' · '+c)));
const last=dates[dates.length-1], from=new Date(last+'T12:00:00Z'); from.setUTCDate(from.getUTCDate()-27);
$('fA').min=$('fB').min=dates[0]; $('fA').max=$('fB').max=last; $('fB').value=last; $('fA').value=from.toISOString().slice(0,10);
const DIAS=['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'];
const f1=v=>v.toLocaleString('es-ES',{maximumFractionDigits:1});
function render(){
  const r=$('fR').value,a=$('fA').value||dates[0],b=$('fB').value||last,mode=$('fM').value;
  const codes=r?[r]:Object.keys(H);
  const day={};                       // fecha -> {hora: pedidos}
  for(const c of codes) for(const d in H[c]){ if(d<a||d>b)continue; const x=H[c][d];
    for(let i=0;i<x.length;i+=4){ if(!x[i+1])continue; (day[d]||(day[d]={})); day[d][x[i]]=(day[d][x[i]]||0)+x[i+1]; } }
  const used=Object.values(day).flatMap(o=>Object.keys(o).map(h=>pos(+h)));
  if(!used.length){$('tab').innerHTML='<tr><td>Sin pedidos en este filtro.</td></tr>';$('nota').textContent='';return;}
  // columnas: del primer al último tramo con actividad en la selección (la madrugada suelta incluida)
  const hours=[]; for(let p=Math.min(...used);p<=Math.max(...used);p++)hours.push((p+7)%24);
  const rows=DIAS.map((n,i)=>({n,ds:Object.keys(day).filter(d=>(new Date(d+'T12:00:00Z').getUTCDay()+6)%7===i)}));
  const cell=(ds,h)=>{const v=ds.map(d=>day[d][h]||0), s=v.reduce((x,y)=>x+y,0);
    if(!ds.length)return '<td>—</td>';
    if(mode==='z'){const z=v.filter(y=>!y).length; return `<td class="${z===ds.length?'zero':''}">${Math.round(100*z/ds.length)} %</td>`;}
    return `<td class="${s?'':'zero'}">${f1(mode==='m'?s/ds.length:s)}</td>`;};
  const total=ds=>{const s=ds.reduce((x,d)=>x+Object.values(day[d]).reduce((p,q)=>p+q,0),0);
    return `<td class="tt">${!ds.length?'—':f1(mode==='t'?s:s/ds.length)}</td>`;};
  const hh=h=>String(h).padStart(2,'0');
  $('tab').innerHTML=`<tr><th>Día (nº de días)</th>${hours.map(h=>`<th>${hh(h)}–${hh((h+1)%24)}</th>`).join('')}<th>${mode==='t'?'Total':'Pedidos/día'}</th></tr>`+
    rows.map(x=>`<tr><td>${x.n} (${x.ds.length})</td>${hours.map(h=>cell(x.ds,h)).join('')}${total(x.ds)}</tr>`).join('')+
    `<tr class="tot"><td>Total (${Object.keys(day).length})</td>${hours.map(h=>cell(Object.keys(day),h)).join('')}${total(Object.keys(day))}</tr>`;
  $('nota').textContent='En rojo, tramos sin ningún pedido. Los días sin ningún pedido en todo el día no se cuentan (cerrado o sin datos).';
}
['fR','fA','fB','fM'].forEach(i=>$(i).onchange=render);
render();
})();
</script></body></html>"""

if __name__ == '__main__':
    instalar(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'mushdrink', 'index.html'), DOC, MARCA, TAB)
