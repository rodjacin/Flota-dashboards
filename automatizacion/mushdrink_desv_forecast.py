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
MARCA = '/*DESV_FC_V2*/'
MARCA_V1 = '/*DESV_FC_V1*/'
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
    <div class="field" style="max-width:170px;justify-content:flex-end"><button id="dfXls" type="button" style="background:var(--panel2);color:var(--txt);border:1px solid var(--line);border-radius:8px;padding:8px 12px;cursor:pointer;font-size:12px;font-weight:600">⬇ Descargar Excel</button></div>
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
  let sortKey='pct', sortDir=1, last=null;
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
    last={out:out,T:T,d:d};
    const nTot=list.reduce((s,f)=>s+Object.keys(FC[f]||{}).length,0);
    $('dfCount').textContent=out.length+' de '+nTot+' restaurantes-día'+(d?'':' · todas las fechas con datos')+' · umbral sobre la desviación redondeada';
  }
  // ---- Excel (.xlsx) de la tabla filtrada, sin librerías (zip sin comprimir) ----
  const CRC=(()=>{const t=new Uint32Array(256);for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=c&1?0xEDB88320^(c>>>1):c>>>1;t[n]=c>>>0;}return t;})();
  const crc32=b=>{let c=0xFFFFFFFF;for(let i=0;i<b.length;i++)c=CRC[(c^b[i])&255]^(c>>>8);return (c^0xFFFFFFFF)>>>0;};
  function zipBlob(files){
    const enc=new TextEncoder(), parts=[], cd=[]; let off=0;
    const u16=v=>[v&255,(v>>8)&255], u32=v=>[v&255,(v>>8)&255,(v>>16)&255,(v>>>24)&255];
    for(const f of files){
      const nb=enc.encode(f[0]), db=enc.encode(f[1]), crc=crc32(db);
      const lh=new Uint8Array([0x50,0x4b,3,4,...u16(20),...u16(0x0800),...u16(0),...u16(0),...u16(0x21),...u32(crc),...u32(db.length),...u32(db.length),...u16(nb.length),...u16(0)]);
      parts.push(lh,nb,db);
      cd.push(new Uint8Array([0x50,0x4b,1,2,...u16(20),...u16(20),...u16(0x0800),...u16(0),...u16(0),...u16(0x21),...u32(crc),...u32(db.length),...u32(db.length),...u16(nb.length),...u16(0),...u16(0),...u16(0),...u16(0),...u32(0),...u32(off)]),nb);
      off+=lh.length+nb.length+db.length;
    }
    let cds=0; cd.forEach(x=>{cds+=x.length;});
    const end=new Uint8Array([0x50,0x4b,5,6,0,0,0,0,...u16(files.length),...u16(files.length),...u32(cds),...u32(off),0,0]);
    return new Blob([...parts,...cd,end],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'});
  }
  const xe=s=>String(s==null?'':s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
  const colL=i=>String.fromCharCode(65+i);
  const serial=f=>Math.round((Date.UTC(+f.slice(0,4),+f.slice(5,7)-1,+f.slice(8,10))-Date.UTC(1899,11,30))/86400000);
  function descargaExcel(){
    if(!last) return;
    const H=COLS.map(c=>c[1]); const rows=[];
    // estilos: 1 cabecera · 2 fecha · 3 % (0,0 %) · 4 decimal · 5 negrita (total) · 6 % negrita · 7 decimal negrita
    const S=(i,v,s)=>v==null||(typeof v==='number'&&isNaN(v))?'<c r="'+colL(i)+'#" s="'+(s||0)+'"/>':(typeof v==='number'?'<c r="'+colL(i)+'#" s="'+(s||0)+'"><v>'+v+'</v></c>':'<c r="'+colL(i)+'#" t="inlineStr" s="'+(s||0)+'"><is><t>'+xe(v)+'</t></is></c>');
    rows.push(H.map((h,i)=>S(i,h,1)).join(''));
    for(const r of last.out){
      rows.push([S(0,serial(r.date),2),S(1,r.code,0),S(2,r.name,0),S(3,r.dowTxt,0),S(4,r.proy,0),S(5,r.real,0),S(6,r.dev,0),S(7,r.pct==null?null:r.pct/100,3),S(8,r.late,0),S(9,r.latePct==null?null:r.latePct/100,3),S(10,r.ratio==null?null:Math.round(r.ratio*10)/10,4)].join(''));
    }
    const T=last.T;
    rows.push([S(0,'Total del filtro',5),S(1,null,5),S(2,null,5),S(3,null,5),S(4,T.p,5),S(5,T.r,5),S(6,T.r-T.p,5),S(7,T.p>0?(T.r-T.p)/T.p:null,6),S(8,T.l,5),S(9,T.r>0?T.l/T.r:null,6),S(10,T.rid>0?Math.round(T.r/T.rid*10)/10:null,7)].join(''));
    const sheet='<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="1" width="12" customWidth="1"/><col min="2" max="2" width="9" customWidth="1"/><col min="3" max="3" width="34" customWidth="1"/><col min="4" max="4" width="12" customWidth="1"/><col min="5" max="11" width="16" customWidth="1"/></cols><sheetData>'+
      rows.map((x,i)=>'<row r="'+(i+1)+'">'+x.replace(/r="([A-K])#"/g,(m,c)=>'r="'+c+(i+1)+'"')+'</row>').join('')+'</sheetData></worksheet>';
    const styles='<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="2"><numFmt numFmtId="164" formatCode="0.0%"/><numFmt numFmtId="165" formatCode="0.0"/></numFmts>'+
      '<fonts count="3"><font><sz val="11"/><name val="Arial"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Arial"/></font><font><b/><sz val="11"/><name val="Arial"/></font></fonts>'+
      '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF1F6F54"/><bgColor indexed="64"/></patternFill></fill></fills>'+
      '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'+
      '<cellXfs count="8"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'+
      '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>'+
      '<xf numFmtId="14" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'+
      '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'+
      '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'+
      '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>'+
      '<xf numFmtId="164" fontId="2" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>'+
      '<xf numFmtId="165" fontId="2" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';
    const files=[
      ['[Content_Types].xml','<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>'],
      ['_rels/.rels','<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'],
      ['xl/workbook.xml','<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Desviación vs forecast" sheetId="1" r:id="rId1"/></sheets></workbook>'],
      ['xl/_rels/workbook.xml.rels','<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>'],
      ['xl/styles.xml',styles],['xl/worksheets/sheet1.xml',sheet]];
    const a=document.createElement('a'); a.href=URL.createObjectURL(zipBlob(files));
    a.download='Desviacion_proyectado_vs_forecast'+(last.d?'_'+last.d:'_todas_las_fechas')+'.xlsx';
    document.body.appendChild(a); a.click(); setTimeout(()=>{URL.revokeObjectURL(a.href); a.remove();},1000);
  }
  $('dfXls').addEventListener('click',descargaExcel);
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
    if MARCA_V1 in doc and MARCA not in doc:      # versión anterior sin botón Excel: se sustituye el bloque entero
        a = doc.find('<div class="desvfc" id="desvFc"')
        b = doc.find('</script>', doc.find(MARCA_V1, a)) if a >= 0 else -1
        if a < 0 or b < 0:
            return doc, 'sin_ancla'
        doc = doc[:a] + doc[b + len('</script>'):]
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
