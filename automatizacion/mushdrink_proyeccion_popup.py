#!/usr/bin/env python3
"""
MushDrink · popup «Proyección vs Real» en la columna «Nº total pedidos» de «Operativa restaurantes» (docs[3]).

Al pulsar el número de pedidos de un restaurante, aparece un popup con:
  · ALMUERZO (13:00–16:00): pedidos proyectados vs reales y % desviación
  · CENA     (20:00–23:00): pedidos proyectados vs reales y % desviación

Además, si el real supera la proyección >10% en ALMUERZO o CENA, aparece ⚠️
junto al número de pedidos en la columna (título tooltip con el detalle).

Los datos de proyección vienen de docs[20] («Proyección vs mes anterior»), accesible
vía window.parent.MD_DOCS[20] desde dentro del iframe de doc3.

Solo aparece el popup cuando hay exactamente una fecha seleccionada en el filtro.
Si no hay proyección para esa fecha/restaurante, se muestra un mensaje claro.

Se ejecuta en cada actualización diaria (mushdrink_dia.py lo llama al final) y se puede
lanzar también de forma independiente:
    python3 automatizacion/mushdrink_proyeccion_popup.py [mushdrink/index.html]
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
J = lambda v: json.dumps(v, ensure_ascii=False, separators=(',', ':'))
MARCA     = '/*__PROY_POPUP__*/'
VERSION   = 'PROY_POPUP_V4'   # bump para re-aplicar si ya existía V1/V2/V3

CSS = """
  td.proy-orders{cursor:pointer;text-decoration:underline dotted;text-underline-offset:3px}
  td.proy-orders:hover{color:var(--accent)}
  td.proy-orders .proy-warn{font-size:.85em;margin-left:3px;cursor:pointer;vertical-align:middle}
  #proyOv .avhd-box{max-width:480px}
  #proyOv .proy-row{display:flex;justify-content:space-between;align-items:baseline;padding:8px 0;border-bottom:1px solid var(--border,#e0e0e0)}
  #proyOv .proy-row:last-child{border-bottom:none}
  #proyOv .proy-label{font-weight:600;font-size:.95em}
  #proyOv .proy-nums{display:flex;gap:16px;font-variant-numeric:tabular-nums;font-size:.93em}
  #proyOv .proy-num{text-align:right;min-width:52px}
  #proyOv .proy-dev{font-size:.85em;padding:2px 6px;border-radius:4px;min-width:52px;text-align:center}
  #proyOv .proy-dev.pos{background:rgba(220,53,69,.12);color:#c82333}
  #proyOv .proy-dev.neg{background:rgba(40,167,69,.12);color:#1e7e34}
  #proyOv .proy-dev.ok{background:rgba(0,0,0,.06);color:var(--fg,#333)}
  #proyOv .proy-no-data{color:var(--muted,#888);font-style:italic;padding:12px 0;text-align:center}
  #proyOv .proy-subhead{font-size:.8em;color:var(--muted,#888);margin-top:2px}
  #proyOv .proy-headers{display:flex;justify-content:flex-end;gap:16px;font-size:.8em;color:var(--muted,#888);padding-bottom:4px;border-bottom:1px solid var(--border,#e0e0e0);margin-bottom:2px}
  #proyOv .proy-hcol{min-width:52px;text-align:right}
  #proyOv .proy-row.proy-alerta .proy-label::after{content:' ⚠️';font-size:.85em}
  #proyOv .proy-motos-row{background:rgba(0,0,0,.025);border-radius:4px;margin-top:-4px;padding:5px 8px}
  #proyOv .proy-motos-label{font-weight:400;font-size:.87em;color:var(--muted,#666)}
  #proyOv .proy-motos-val{font-weight:700;color:var(--accent,#2563eb)}
"""

JS = MARCA + r"""/*PROY_POPUP_V4*/
// En doc20: const A = { P: { 'YYYY-MM-DD': { 'codigoRest': [[slot, real, factor, proy, ?], ...] } } }
// slot = hora*2  (slot 26=13:00, slot 40=20:00, slot 4=02:00)
// factor (índice 2) = moteros proyectados esa media hora
// proy   (índice 3) = pedidos proyectados esa media hora
// Franjas normales vs LN (nombre termina en " LN")
const PROY_FRANJAS_NORMAL = [
  {id:'almuerzo', label:'ALMUERZO', slots:[26,27,28,29,30,31], horas:'13:00–16:00'},
  {id:'cena',     label:'CENA',     slots:[40,41,42,43,44,45], horas:'20:00–23:00'},
];
const PROY_FRANJAS_LN = [
  {id:'ln', label:'LATE NIGHT', slots:[4,5,6,7], horas:'02:00–04:00'},
];
function proyFranjas(name){ return /\bLN$/i.test((name||'').trim()) ? PROY_FRANJAS_LN : PROY_FRANJAS_NORMAL; }
function proyGetA(){
  try{
    const docs=window.parent&&window.parent.MD_DOCS;
    if(!docs||!docs[20]) return null;
    const d=docs[20];
    const idx=d.indexOf('const A={');
    if(idx<0) return null;
    // Extraer el objeto completo contando llaves (evita regex lazy)
    let start=idx+8, depth=0, i=start;
    for(;i<d.length;i++){
      if(d[i]==='{') depth++;
      else if(d[i]==='}'){depth--; if(depth===0){i++;break;}}
    }
    return JSON.parse(d.slice(start,i));
  }catch(e){ return null; }
}
function proyCalc(A, fecha, code, name){
  const P=A&&A.P&&A.P[fecha];
  if(!P) return null;
  const datos=P[String(code)]||P[code];
  if(!datos) return null;
  return proyFranjas(name).map(f=>{
    const filas=datos.filter(r=>f.slots.includes(r[0]));
    const real=filas.reduce((s,r)=>s+r[1],0);
    const proy=filas.reduce((s,r)=>s+(r[3]||0),0);
    // factor = moteros proyectados por media hora; tomamos el máximo de la franja
    const motosProy=filas.length ? Math.max(...filas.map(r=>r[2]||0)) : null;
    return {id:f.id,label:f.label,horas:f.horas,real,proy,motosProy,
      dev: proy>0 ? Math.round((real-proy)/proy*100) : null};
  });
}
// Devuelve {alerta:bool, titulo:string} para el icono en la columna
function proyAlerta(A, fecha, code, name){
  if(!A||!fecha) return {alerta:false,titulo:''};
  const franjas=proyCalc(A,fecha,code,name);
  if(!franjas) return {alerta:false,titulo:''};
  const alertas=franjas.filter(f=>f.dev!==null&&f.dev>10);
  if(!alertas.length) return {alerta:false,titulo:''};
  const txt=alertas.map(f=>`${f.label}: +${f.dev}% sobre proyección`).join(' · ');
  return {alerta:true,titulo:txt};
}
function proyOpen(title, code, fecha, name){
  let ov=document.getElementById('proyOv');
  if(!ov){
    ov=document.createElement('div'); ov.id='proyOv'; ov.className='avhd-ov';
    ov.innerHTML='<div class="avhd-box"><div class="avhd-hd"><b id="proyT"></b><span id="proyS"></span><button id="proyX">Cerrar</button></div><div class="avhd-bd" id="proyBd"></div></div>';
    document.body.appendChild(ov);
    ov.addEventListener('click',e=>{if(e.target===ov||e.target.id==='proyX')ov.classList.remove('on');});
    document.addEventListener('keydown',e=>{if(e.key==='Escape')ov.classList.remove('on');});
  }
  document.getElementById('proyT').textContent=title;
  document.getElementById('proyS').textContent='';
  const bd=document.getElementById('proyBd');
  if(!fecha){
    bd.innerHTML='<p class="proy-no-data">Selecciona una fecha concreta en el filtro para ver la proyección.</p>';
    ov.classList.add('on'); return;
  }
  const A=proyGetA();
  const franjas=A?proyCalc(A,fecha,code,name):null;
  if(!A){
    bd.innerHTML='<p class="proy-no-data">No se pudo leer los datos de proyección (pestaña 20).</p>';
    ov.classList.add('on'); return;
  }
  if(!franjas){
    bd.innerHTML=`<p class="proy-no-data">Sin proyección disponible para este restaurante el ${fecha.slice(8)}/${fecha.slice(5,7)}.</p>`;
    ov.classList.add('on'); return;
  }
  const fmtDev=d=>{
    if(d===null) return '<span class="proy-dev ok">—</span>';
    const cls=d>5?'pos':d<-5?'neg':'ok';
    const sign=d>0?'+':'';
    return `<span class="proy-dev ${cls}">${sign}${d}%</span>`;
  };
  bd.innerHTML=
    `<div class="proy-headers"><span class="proy-hcol">Proyec.</span><span class="proy-hcol">Real</span><span class="proy-hcol">Desv.</span></div>`+
    franjas.map(f=>`
      <div class="proy-row${f.dev!==null&&f.dev>10?' proy-alerta':''}">
        <div>
          <div class="proy-label">${f.label}</div>
          <div class="proy-subhead">${f.horas}</div>
        </div>
        <div class="proy-nums">
          <div class="proy-num">${f.proy}</div>
          <div class="proy-num"><b>${f.real}</b></div>
          <div class="proy-num">${fmtDev(f.dev)}</div>
        </div>
      </div>`+
      (f.motosProy!=null?`
      <div class="proy-row proy-motos-row">
        <div>
          <div class="proy-label proy-motos-label">↳ Moteros proyectados</div>
          <div class="proy-subhead">pico de la franja</div>
        </div>
        <div class="proy-nums">
          <div class="proy-num proy-motos-val">${f.motosProy}</div>
          <div class="proy-num">—</div>
          <div class="proy-num">—</div>
        </div>
      </div>`:'')
    ).join('');
  ov.classList.add('on');
}
// Actualiza iconos ⚠️ en las celdas proy-orders según proyección cargada
function proyActualizaIconos(){
  const fecha=document.querySelector('[data-proy-fecha]')?.dataset?.proyFecha||'';
  if(!fecha) return;
  const A=proyGetA();
  document.querySelectorAll('td.proy-orders').forEach(td=>{
    const code=td.dataset.c;
    const {alerta,titulo}=proyAlerta(A,fecha,code);
    let ico=td.querySelector('.proy-warn');
    if(alerta){
      if(!ico){ ico=document.createElement('span'); ico.className='proy-warn'; ico.textContent='⚠️'; td.appendChild(ico); }
      ico.title=titulo;
    } else {
      if(ico) ico.remove();
    }
  });
}
"""

# Ancla: la celda nOrders tal como aparece en el render() de doc3
ANCLA_TD = '`<td class="sep">${int(r.nOrders)}</td>`'

# Nueva celda: muestra el número + icono ⚠️ dinámico si hay alerta
# La lógica de alerta se calcula en el listener de click y en proyActualizaIconos()
NUEVA_TD = ('`<td class="sep proy-orders" data-c="${r.code}" '
            'title="Pulsa para ver proyección vs real de almuerzo y cena">'
            '${int(r.nOrders)}</td>`')

# Ancla para enlazar el click de las celdas (añadir justo antes del bloque de avhd)
ANCLA_CLICK = "  tb.querySelectorAll('td.avhd').forEach("

# Listener: click abre popup; también marca la fecha activa en la tabla para actualizaIconos
NUEVO_CLICK = (
    "  (function(){\n"
    "    const fecha=F&&F.date&&F.date.value||'';\n"
    "    tb.dataset.proyFecha=fecha;\n"
    "    const A=proyGetA();\n"
    "    tb.querySelectorAll('td.proy-orders').forEach(td=>{\n"
    "      const code=td.dataset.c;\n"
    "      const rr=out.find(x=>String(x.code)===code);\n"
    "      const rname=rr?rr.name:'';\n"
    "      if(A&&fecha){\n"
    "        const {alerta,titulo}=proyAlerta(A,fecha,code,rname);\n"
    "        let ico=td.querySelector('.proy-warn');\n"
    "        if(alerta){ if(!ico){ico=document.createElement('span');ico.className='proy-warn';ico.textContent='⚠️';td.appendChild(ico);} ico.title=titulo; }\n"
    "        else { if(ico) ico.remove(); }\n"
    "      }\n"
    "      td.onclick=()=>{\n"
    "        const r=out.find(x=>String(x.code)===td.dataset.c);\n"
    "        if(r) proyOpen(r.name+' · Proyección vs real',r.code,fecha||null,r.name);\n"
    "      };\n"
    "    });\n"
    "  })();\n"
)


def _strip_old(doc):
    """Elimina el bloque JS de V1 si está presente, para sustituirlo por V2."""
    # El JS V1 empieza con MARCA y termina justo antes de la siguiente marca de referencia
    if MARCA not in doc:
        return doc, False
    # Detectar versión actual
    version_actual = ''
    m = re.search(r'/\*__PROY_POPUP__\*/\s*/\*(PROY_POPUP_V\d+)\*/', doc)
    if m:
        version_actual = m.group(1)
    if version_actual == VERSION:
        return doc, True   # ya es la versión correcta, nada que hacer
    # Versión antigua: eliminar el bloque JS (desde MARCA hasta la siguiente /*__ marca */)
    pat = re.compile(r'/\*__PROY_POPUP__\*/.*?(?=/\*__[A-Z])', re.DOTALL)
    doc = pat.sub('', doc, count=1)
    return doc, False


def parchea(doc):
    """Añade/actualiza el popup de proyección en doc3. Idempotente por versión."""
    doc, ya_ok = _strip_old(doc)
    if ya_ok:
        return doc, False   # ya tiene la versión actual

    # Si strip eliminó la MARCA, ya no está; si nunca estuvo, tampoco
    # Verificar anclas (pueden haberse parcheado antes: buscar NUEVA_TD como alternativa)
    ancla_td_ok = ANCLA_TD in doc or 'proy-orders' in doc
    ancla_click_ok = ANCLA_CLICK in doc

    if not ancla_td_ok:
        sys.exit('mushdrink_proyeccion_popup: ancla TD no encontrada')
    if not ancla_click_ok:
        sys.exit('mushdrink_proyeccion_popup: ancla click avhd no encontrada')

    # 1. CSS: sustituir bloque anterior si existe, o añadir
    if 'td.proy-orders' in doc:
        # Reemplazar el bloque CSS existente
        doc = re.sub(r'td\.proy-orders\{.*?#proyOv \.proy-hcol\{[^}]+\}', CSS.strip(), doc, count=1, flags=re.DOTALL)
    else:
        doc = doc.replace('</style>', CSS + '</style>', 1)

    # 2. JS: insertar antes de la siguiente marca de referencia
    for marca_ref in ('/*__AVHD__*/', '/*__PIN_OPERATIVA__*/'):
        if marca_ref in doc:
            doc = doc.replace(marca_ref, JS + '\n' + marca_ref, 1)
            break
    else:
        doc = doc.replace('</script>', JS + '\n</script>', 1)

    # 3. Celda TD: si ya tiene proy-orders (V1), reemplazar; si no, reemplazar ancla original
    if 'proy-orders' in doc and ANCLA_TD not in doc:
        # Reemplazar la celda V1 por V2 (que ya no lleva data-d inline)
        old_td = ('`<td class="sep proy-orders" data-c="${r.code}" '
                  'data-d="${F&&F.date&&F.date.value||\'\'}" '
                  'title="Pulsa para ver proyección vs real de almuerzo y cena">'
                  '${int(r.nOrders)}</td>`')
        doc = doc.replace(old_td, NUEVA_TD, 1)
    else:
        doc = doc.replace(ANCLA_TD, NUEVA_TD, 1)

    # 4. Listener click: si ya tiene el bloque V1, reemplazarlo; si no, insertar
    old_click_v1 = (
        "  tb.querySelectorAll('td.proy-orders').forEach(td=>{\n"
        "    td.onclick=()=>{\n"
        "      const r=out.find(x=>String(x.code)===td.dataset.c);\n"
        "      if(r) proyOpen(r.name+' · Proyección vs real',r.code,td.dataset.d||null);\n"
        "    };\n"
        "  });\n"
    )
    if old_click_v1 in doc:
        doc = doc.replace(old_click_v1, NUEVO_CLICK, 1)
    elif NUEVO_CLICK in doc:
        pass  # ya tiene el click correcto (re-parcheo de CSS/JS solamente)
    else:
        doc = doc.replace(ANCLA_CLICK, NUEVO_CLICK + ANCLA_CLICK, 1)

    return doc, True


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'mushdrink', 'index.html')
    h = open(p, encoding='utf-8').read()
    i0 = h.index('const DOCS=') + len('const DOCS=')
    docs, e0 = json.JSONDecoder().raw_decode(h[i0:])

    docs[3], nuevo = parchea(docs[3])

    body = "[" + ",\n".join(json.dumps(x, ensure_ascii=False).replace('</', '<\\/') for x in docs) + "]"
    open(p, 'w', encoding='utf-8').write(h[:i0] + body + h[i0 + e0:])

    estado = 'popup V2 aplicado (alerta ⚠️ añadida)' if nuevo else 'ya en versión actual (sin cambios)'
    print(f'mushdrink_proyeccion_popup: {estado} · doc3 Operativa restaurantes')


if __name__ == '__main__':
    main()
