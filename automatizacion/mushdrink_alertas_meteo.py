# -*- coding: utf-8 -*-
"""
MushDrink · alertas meteorológicas en Operativa restaurantes.

Inyecta un icono de alerta (🌧️ amarillo, 🟠 naranja, 🔴 rojo) junto al nombre del restaurante
cuando existe un aviso activo de AEMET para la zona/provincia del restaurante en la fecha seleccionada.

Las alertas se almacenan en docs[3] como comentario JSON al final, con el marcador:
  /*__METEO_ALERTS__*/
  const METEO_ALERTS={...};

El JS lee esa constante y aplica el icono dinámicamente al renderizar la tabla,
usando el campo r.zona de DS y el nombre del restaurante.

Uso:
    python3 mushdrink_alertas_meteo.py [mushdrink/index.html]

Llamado automáticamente por mushdrink_dia.py si se detecta la presencia del marcador
o si se pasa --alertas-meteo.
"""
import sys, os, re, json

HERE = os.path.dirname(__file__)
VERSION = 'METEO_V2'
MARCA = '/*__METEO_ALERTS__*/'

# ---------------------------------------------------------------------------
# Base de datos de alertas meteorológicas
# Estructura: { 'YYYY-MM-DD': [ {nivel, tipo, zonas: [str], prov: [str], desc} ] }
# zonas: coincide con el campo r.zona de DS (mayúsculas)
# prov:  palabras clave en el nombre del restaurante o zona (mayúsculas)
# ---------------------------------------------------------------------------
ALERTAS_DB = {
    '2026-12-06': [
        {
            'nivel': 'amarillo',
            'tipo': 'lluvia',
            'emoji': '🌧️',
            'zonas': ['LEVANTE NORTE', 'LEVANTE CENTRO'],
            'prov': ['VALENCIA', 'ALICANTE', 'LEVANTE'],
            'desc': 'Aviso amarillo AEMET por lluvias · litoral sur Valencia y litoral norte Alicante · 04:00–23:59',
        },
    ],
}

# ---------------------------------------------------------------------------
# CSS inyectado una sola vez
# ---------------------------------------------------------------------------
CSS = """
/* __METEO_ALERTS__ - alertas meteorológicas en nombre restaurante */
.meteo-ico{margin-left:4px;font-size:.9em;cursor:default;vertical-align:middle;}
.meteo-ico[data-nivel="amarillo"]{filter:drop-shadow(0 0 2px rgba(224,169,74,.5));}
.meteo-ico[data-nivel="naranja"]{filter:drop-shadow(0 0 2px rgba(229,98,77,.5));}
.meteo-ico[data-nivel="rojo"]{filter:drop-shadow(0 0 3px rgba(229,30,30,.7));}
"""

# ---------------------------------------------------------------------------
# JS inyectado; lee METEO_ALERTS y aplica iconos en la celda de nombre
# ---------------------------------------------------------------------------
JS = r"""/*__METEO_ALERTS__*/
/*METEO_V2*/
// Lee la tabla DS y aplica iconos meteorológicos según METEO_ALERTS
(function(){
  const MA = typeof METEO_ALERTS !== 'undefined' ? METEO_ALERTS : null;
  if(!MA) return;
  function meteoAplicar(tb, fecha){
    if(!fecha || !MA[fecha]) {
      tb.querySelectorAll('.meteo-ico').forEach(e=>e.remove());
      return;
    }
    const alertas = MA[fecha];
    tb.querySelectorAll('div.rest.meteo-name').forEach(div=>{
      div.querySelectorAll('.meteo-ico').forEach(e=>e.remove());
      const code = div.dataset.mc;
      const zona = (div.dataset.mz||'').toUpperCase();
      const nombre = (div.dataset.mn||'').toUpperCase();
      alertas.forEach(a=>{
        const zonaMatch = a.zonas.some(z=>zona.includes(z));
        const provMatch = a.prov.some(p=>nombre.includes(p)||zona.includes(p));
        if(zonaMatch || provMatch){
          const ico = document.createElement('span');
          ico.className = 'meteo-ico';
          ico.dataset.nivel = a.nivel;
          ico.textContent = a.emoji;
          ico.title = a.desc;
          div.appendChild(ico);
        }
      });
    });
  }
  // Hook: observar cambios en la tabla (re-render al cambiar filtro de fecha)
  function hookTabla(){
    const tbody = document.querySelector('table tbody');
    const tbl   = document.querySelector('table');
    const tb    = tbody || tbl;
    if(!tb) return;
    // Leer fecha activa: data-proy-fecha es seteado por mushdrink_proyeccion_popup
    function getFecha(){
      const t = document.querySelector('table');
      if(t && t.dataset.proyFecha) return t.dataset.proyFecha;
      const inp = document.querySelector('[data-proy-fecha]');
      if(inp) return inp.dataset.proyFecha||'';
      const sel = document.querySelector('input[type=date]');
      if(sel) return sel.value||'';
      return '';
    }
    meteoAplicar(tb, getFecha());
    // Observer sobre tbody: re-render de filas (el innerHTML cambia al filtrar)
    const obsBody = new MutationObserver(()=>meteoAplicar(tb, getFecha()));
    obsBody.observe(tb, {childList:true, subtree:true});
    // Observer sobre la tabla: detectar cambio de data-proy-fecha (seteado por popup proyección)
    if(tbl){
      const obsAttr = new MutationObserver(muts=>{
        muts.forEach(m=>{ if(m.attributeName==='data-proy-fecha') meteoAplicar(tb, getFecha()); });
      });
      obsAttr.observe(tbl, {attributes:true, attributeFilter:['data-proy-fecha']});
    }
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', hookTabla);
  else hookTabla();
  // Exponer para llamada manual
  window.meteoAplicar = meteoAplicar;
})();
"""

# ---------------------------------------------------------------------------
# Ancla: celda del nombre del restaurante en el render() de doc3
# La fila de cada restaurante empieza con:
#   `<td class="l stick"><div class="rest">${r.name||'—'}</div></td>`
# Añadimos data-mc, data-mz, data-mn y clase meteo-name al div interno
# ---------------------------------------------------------------------------
ANCLA_NAME_TD = "`<td class=\"l stick\"><div class=\"rest\">${r.name||'\\u2014'}</div></td>`"
NUEVA_NAME_TD  = ("`<td class=\"l stick\"><div class=\"rest meteo-name\" "
                  "data-mc=\"${r.code}\" data-mz=\"${r.zona||\\'\\'}\" data-mn=\"${r.name}\">"
                  "${r.name||'\\u2014'}</div></td>`")

# Ancla literal en el archivo (Python string con escapes reales)
ANCLA_NAME_REAL = "`<td class=\"l stick\"><div class=\"rest\">${r.name||'\\u2014'}</div></td>`"

# Ancla alternativa si ya fue parcheado por versión anterior
ANCLA_NAME_TD_V0 = 'class="rest meteo-name"'


def _alertas_json(html):
    """Genera const METEO_ALERTS con todas las alertas de la DB."""
    return 'const METEO_ALERTS=' + json.dumps(ALERTAS_DB, ensure_ascii=False) + ';'


def _strip_old(doc):
    """Elimina bloque METEO anterior si existe y no es la versión actual."""
    if MARCA not in doc:
        return doc, False
    m = re.search(r'/\*__METEO_ALERTS__\*/\s*/\*(METEO_V\d+)\*/', doc)
    if m and m.group(1) == VERSION:
        return doc, True  # ya OK
    # Eliminar bloque antiguo (hasta la siguiente marca __XX__)
    pat = re.compile(r'/\*__METEO_ALERTS__\*/.*?(?=/\*__[A-Z])', re.DOTALL)
    doc = pat.sub('', doc, count=1)
    return doc, False


def parchea(doc):
    """Añade o actualiza el sistema de alertas meteorológicas en doc3. Idempotente."""
    doc, ya_ok = _strip_old(doc)
    if ya_ok:
        return doc, False

    # 1. CSS
    if '.meteo-ico' not in doc:
        doc = doc.replace('</style>', CSS + '</style>', 1)

    # 2. JS + METEO_ALERTS — insertar antes de la siguiente marca de referencia o al final de script
    alerts_const = '\n' + _alertas_json(doc) + '\n'
    js_block = alerts_const + JS + '\n'
    for marca_ref in ('/*__PROY_POPUP__*/', '/*__AVHD__*/', '/*__PIN_OPERATIVA__*/'):
        if marca_ref in doc:
            doc = doc.replace(marca_ref, js_block + marca_ref, 1)
            break
    else:
        doc = doc.replace('</script>', js_block + '</script>', 1)

    # 3. Celda nombre: añadir clase meteo-name y data-mc/mz/mn al div.rest
    # El template literal en el código fuente es:
    #   `<td class="l stick"><div class="rest">${r.name||'—'}</div></td>`
    # (el '—' está como literal em-dash en el JS)
    if ANCLA_NAME_TD_V0 not in doc:
        # Usar regex para encontrar el div.rest dentro del template literal
        pat = re.compile(
            r'(<td class="l stick"><div class="rest">)'
            r'(\$\{r\.name\|\|[^}]+\})'
            r'(</div></td>)`'
        )
        def repl(m):
            return (
                '<td class="l stick">'
                '<div class="rest meteo-name" '
                'data-mc="${r.code}" data-mz="${r.zona||\'\'}" data-mn="${r.name}">'
                + m.group(2) +
                '</div></td>`'
            )
        new_doc, n = pat.subn(repl, doc, count=1)
        if n:
            doc = new_doc
        else:
            print('mushdrink_alertas_meteo: WARNING – ancla celda nombre no encontrada, iconos no se aplicarán al nombre')

    return doc, True


def actualizar_alertas(doc):
    """Actualiza solo el JSON de METEO_ALERTS sin re-inyectar todo el JS (uso futuro)."""
    nuevo_json = _alertas_json(doc)
    pat = re.compile(r'const METEO_ALERTS=\{[^;]+\};')
    if pat.search(doc):
        return pat.sub(nuevo_json, doc, count=1), True
    return doc, False


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'mushdrink', 'index.html')
    h = open(p, encoding='utf-8').read()
    i0 = h.index('const DOCS=') + len('const DOCS=')
    docs, e0 = json.JSONDecoder().raw_decode(h[i0:])

    # parchea es idempotente por versión: si VERSION coincide, no toca nada;
    # si es distinta, elimina el bloque viejo y re-inyecta todo.
    # Si ya está en la versión correcta, solo actualiza el JSON con actualizar_alertas.
    d3_orig = docs[3]
    docs[3], nuevo = parchea(docs[3])
    if not nuevo and VERSION in d3_orig:
        # Ya en versión actual: actualizar solo el JSON de alertas
        docs[3], _ = actualizar_alertas(docs[3])
        estado = 'ya en versión actual · METEO_ALERTS JSON actualizado'
    else:
        estado = 'alertas meteo inyectadas (v' + VERSION + ')' if nuevo else 'ya en versión actual (sin cambios)'

    body = '[' + ',\n'.join(json.dumps(x, ensure_ascii=False).replace('</', '<\\/') for x in docs) + ']'
    open(p, 'w', encoding='utf-8').write(h[:i0] + body + h[i0 + e0:])
    print(f'mushdrink_alertas_meteo: {estado} · doc3 Operativa restaurantes')


if __name__ == '__main__':
    main()
