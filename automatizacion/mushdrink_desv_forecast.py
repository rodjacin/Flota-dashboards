#!/usr/bin/env python3
"""
MushDrink · «Operativa restaurantes» (docs[3]): tabla «Desviación proyectado vs forecast».

Una fila por restaurante y fecha, con:
  Fecha · Bkcode · Restaurante · Día · Volumen proyectado · Volumen real · Desviación (real − proyectado) ·
  Desviación % · Pedidos >45 min · % pedidos >45 min · Ratio pedidos/rider
Filtros propios: fecha, tipo (BK / PLK), zona de reparto y desviación (por debajo / por encima / ambas, con umbral %).
Por defecto: la última fecha con datos reales y los restaurantes ≥30 % por debajo de la proyección.

Datos:
  · Volumen proyectado = total diario del Excel de forecast semanal (columna TOTAL). Se guarda como
    automatizacion/entradas/forecast_diario_*.csv (Fecha AAAA-MM-DD, Bkcode, Restaurante, TOTAL); si una fecha/código
    aparece en varios ficheros, gana el último por nombre. Cada semana basta con añadir el CSV nuevo.
  · Volumen real, pedidos >45, riders = DS.rows de la propia pestaña (pedidos entregados del día operativo
    07:00-06:59), así que se actualiza solo con la carga diaria. Sin fila real ese día → real 0 (restaurante sin pedidos).

Se inserta justo antes de </body> de doc3. Idempotente: si ya existe, solo refresca los datos del forecast.
Lo llama mushdrink_dia.py al final; también se puede lanzar solo:
    python3 automatizacion/mushdrink_desv_forecast.py [mushdrink/index.html]
"""
import csv, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MARCA = '/*DESV_FC_V1*/'
D0, D1 = '/*DESV_FC_DATA*/', '/*END_DESV_FC_DATA*/'

HTML = """
<div class="desvfc" id="desvFc" style="margin-top:30px">
  <h1 style="font-size:17px">Desviación proyectado vs forecast</h1>
  <p class="sub" style="margin:0 0 10px">Volumen real de pedidos entregados del día operativo frente al volumen proyectado (forecast diario). Desviación = real − proyectado.</p>
  <div class="filters">
    <div class="field"><label>Fecha</label><select id="dfDate"></select></div>
    <div class="field" style="max-width:150px"><label>Tipo</label><select id="dfType"><option value="">Todos</option><option value="BK">BK</option><option value="PLK">PLK</option></select></div>
    <div class="field"><label>Zona de reparto</label><select id="dfZona"></select></div>
    <div class="field"><label>Desviación</label><select id="dfMode"><option value="low">Por debajo de la proyección</option><option value="high">Por encima de la proyección</option><option value="both">Por debajo o por encima</option><option value="all">Todos los restaurantes</option></select></div>
    <div class="field" style="max-width:110px"><label>Umbral (%)</label><input id="dfTh" type="number" min="0" max="100" step="5" value="30" style="width:100%"></div>
  </div>
  <div class="tablewrap" style="overflow:auto;max-height:640px"><table id="dfTable"><thead><tr id="dfHead"></tr></thead><tbody id="dfBody"></tbody><tfoot id="dfFoot"></tfoot></table></div>
  <div class="count" id="dfCount"></div>
</div>
"""

JS = r"""<script>
""" + MARCA + r"""
(function(){
try{
  if(typeof DS==='undefined'||!document.getElementById('desvFc')) return;
  const FC=""" + D0 + """{}""" + D1 + r""";
  const DOWL=['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'];
  const $=id=>document.getElementById(id);
  const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const fmtN=(v,d)=>v==null||isNaN(v)?'—':v.toLocaleString('es-ES',{minimumFractionDigits:d||0,maximumFractionDigits:d||0});
  const fmtS=(v,d)=>v==null||isNaN(v)?'—':(v>0?'+':'')+fmtN(v,d);
  const fmtD=f=>f.slice(8)+'/'+f.slice(5,7)+'/'+f.slice(0,4);
  const byC={}; DS.restaurants.forEach(r=>{byC[r.code]=r;});
  const real={}; const withData=new Set();
  DS.rows.forEach(r=>{(real[r.date]||(real[r.date]={}))[r.code]=r; withData.add(r.date);});
  const dates=Object.keys(FC).filter(f=>withData.has(f)).sort();
  const dSel=$('dfDate');
  dSel.innerHTML=dates.slice().reverse().map(f=>'<option value="'+f+'">'+fmtD(f)+' · '+DOWL[(new Date(f+'T12:00:00').getDay()+6)%7]+'</option>').join('')+'<option value="">Todas las fechas</option>';
  const zonas=[...new Set(DS.restaurants.map(r=>r.zona||''))].filter(Boolean).sort();
  $('dfZona').innerHTML='<option value="">Todas</option>'+zonas.map(z=>'<option value="'+esc(z)+'">'+esc(z)+'</option>').join('')+'<option value="__none">(sin zona)</option>';
  const COLS=[['date','Fecha','l'],['code','Bkcode','l'],['name','Restaurante','l'],['dow','Día','l'],['proy','Volumen proyectado',''],['real','Volumen real',''],
    ['dev','Desviación (real − proyectado)',''],['pct','Desviación %',''],['late','Pedidos >45 min',''],['latePct','% pedidos >45 min',''],['ratio','Ratio pedidos/rider','']];
  let sortKey='pct', sortDir=1;
  $('dfHead').innerHTML=COLS.map(c=>'<th class="'+c[2]+'" data-k="'+c[0]+'">'+c[1]+'<span class="arw"></span></th>').join('');
  $('dfHead').addEventListener('click',e=>{const th=e.target.closest('th'); if(!th) return; const k=th.dataset.k; if(sortKey===k) sortDir=-sortDir; else {sortKey=k; sortDir=(k==='name'||k==='date'||k==='code'||k==='dow')?1:1;} render();});
  function isPLK(nm){return /^\s*PLK/i.test(nm||'');}
  function render(){
    const d=dSel.value, ty=$('dfType').value, zn=$('dfZona').value, mode=$('dfMode').value, th=Math.abs(parseFloat($('dfTh').value)||0);
    const list=d?[d]:dates; const out=[];
    for(const f of list){
      const fc=FC[f]||{}; const dow=(new Date(f+'T12:00:00').getDay()+6)%7;
      for(const c of Object.keys(fc)){
        const R=byC[c]; const nm=fc[c][1]||(R&&R.name)||String(c); const proy=fc[c][0];
        if(ty){ const plk=isPLK((R&&R.name)||nm)||isPLK(nm); if(ty==='PLK'&&!plk) continue; if(ty==='BK'&&plk) continue; }
        const z=(R&&R.zona)||''; if(zn==='__none'){ if(z) continue; } else if(zn&&z!==zn) continue;
        const rr=(real[f]||{})[c]; const rv=rr?rr.orders:0; const dev=rv-proy; const pct=proy>0?dev/proy*100:null;
        const pr=pct==null?null:Math.round(pct);
        if(mode==='low'&&!(pr!=null&&pr<=-th)) continue;
        if(mode==='high'&&!(pr!=null&&pr>=th)) continue;
        if(mode==='both'&&!(pr!=null&&Math.abs(pr)>=th)) continue;
        const late=rr?rr.late45:0; const rid=rr?rr.riders.length:0;
        out.push({date:f,code:+c,name:nm,dow:dow,dowTxt:DOWL[dow],proy:proy,real:rv,dev:dev,pct:pct,late:late,latePct:rv>0?late/rv*100:null,ratio:rid>0?rv/rid:null,rid:rid});
      }
    }
    out.sort((a,b)=>{ let x=a[sortKey],y=b[sortKey]; const nx=x==null,ny=y==null; if(nx||ny) return nx&&ny?0:(nx?1:-1);
      if(typeof x==='string') return sortDir*x.localeCompare(y,'es'); return sortDir*(x-y)||a.date.localeCompare(b.date)||a.code-b.code; });
    $('dfHead').querySelectorAll('th').forEach(th=>{const s=th.querySelector('.arw'); if(s) s.textContent=th.dataset.k===sortKey?(sortDir>0?' ▲':' ▼'):'';});
    const col=p=>p==null?'':(Math.round(p)<=-th&&th>0?' style="color:var(--bad)"':(Math.round(p)>=th&&th>0?' style="color:var(--ok)"':''));
    $('dfBody').innerHTML=out.length?out.map(r=>'<tr><td class="l">'+fmtD(r.date)+'</td><td class="l">'+r.code+'</td><td class="l">'+esc(r.name)+'</td><td class="l">'+r.dowTxt+'</td>'+
      '<td>'+fmtN(r.proy)+'</td><td>'+fmtN(r.real)+'</td><td'+col(r.pct)+'>'+fmtS(r.dev)+'</td><td'+col(r.pct)+'>'+(r.pct==null?'—':fmtS(r.pct,1)+'%')+'</td>'+
      '<td>'+fmtN(r.late)+'</td><td>'+(r.latePct==null?'—':fmtN(r.latePct,1)+'%')+'</td><td>'+fmtN(r.ratio,1)+'</td></tr>').join(''):'<tr><td class="l" colspan="11" style="padding:14px">Sin restaurantes para el filtro seleccionado.</td></tr>';
    const T=out.reduce((a,r)=>{a.p+=r.proy;a.r+=r.real;a.l+=r.late;a.rid+=r.rid;return a;},{p:0,r:0,l:0,rid:0});
    $('dfFoot').innerHTML=out.length?'<tr style="font-weight:650"><td class="l" colspan="4">Total del filtro</td><td>'+fmtN(T.p)+'</td><td>'+fmtN(T.r)+'</td><td>'+fmtS(T.r-T.p)+'</td><td>'+(T.p>0?fmtS((T.r-T.p)/T.p*100,1)+'%':'—')+'</td><td>'+fmtN(T.l)+'</td><td>'+(T.r>0?fmtN(T.l/T.r*100,1)+'%':'—')+'</td><td>'+(T.rid>0?fmtN(T.r/T.rid,1):'—')+'</td></tr>':'';
    const nTot=list.reduce((s,f)=>s+Object.keys(FC[f]||{}).length,0);
    $('dfCount').textContent=out.length+' de '+nTot+' restaurantes-día'+(d?'':' · todas las fechas con datos')+' · umbral sobre la desviación redondeada';
  }
  ['dfDate','dfType','dfZona','dfMode'].forEach(id=>$(id).addEventListener('change',render));
  $('dfTh').addEventListener('input',render);
  render();
}catch(err){ console.error('DESV_FC',err); }
})();
</script>
"""


def lee_forecast():
    fc = {}
    for p in sorted(glob.glob(os.path.join(HERE, 'entradas', 'forecast_diario_*.csv'))):
        with open(p, encoding='utf-8-sig', newline='') as f:
            for r in csv.DictReader(f):
                fc.setdefault(r['Fecha'].strip(), {})[str(int(r['Bkcode']))] = [int(float(r['TOTAL'])), r['Restaurante'].strip()]
    return fc


def parchea(doc, fc):
    """Devuelve (doc, estado): 'nuevo' | 'datos' (refresca datos) | 'sin_ancla'."""
    data = json.dumps(fc, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    if MARCA in doc:
        pat = re.compile(re.escape(D0) + r'.*?' + re.escape(D1), re.DOTALL)
        if not pat.search(doc):
            return doc, 'sin_ancla'
        return pat.sub(lambda m: D0 + data + D1, doc, count=1), 'datos'
    k = doc.rfind('</body>')
    if k < 0 or 'DS' not in doc:
        return doc, 'sin_ancla'
    bloque = HTML + JS.replace(D0 + '{}' + D1, D0 + data + D1, 1)
    return doc[:k] + bloque + doc[k:], 'nuevo'


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'mushdrink', 'index.html')
    fc = lee_forecast()
    if not fc:
        print('mushdrink_desv_forecast: sin automatizacion/entradas/forecast_diario_*.csv; no se toca nada')
        return
    h = open(p, encoding='utf-8').read()
    i0 = h.index('const DOCS=') + len('const DOCS=')
    docs, e0 = json.JSONDecoder().raw_decode(h[i0:])
    docs[3], estado = parchea(docs[3], fc)
    if estado in ('nuevo', 'datos'):
        body = "[" + ",\n".join(json.dumps(x, ensure_ascii=False).replace('</', '<\\/') for x in docs) + "]"
        open(p, 'w', encoding='utf-8').write(h[:i0] + body + h[i0 + e0:])
    n = sum(len(v) for v in fc.values())
    msg = {'nuevo': 'tabla añadida', 'datos': 'tabla ya existente: forecast actualizado',
           'sin_ancla': 'AVISO: no se pudo insertar/actualizar en doc3; no se toca nada'}[estado]
    print(f'mushdrink_desv_forecast: {msg} · {len(fc)} fechas, {n} filas de forecast')


if __name__ == '__main__':
    main()
