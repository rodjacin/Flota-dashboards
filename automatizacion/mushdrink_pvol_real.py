#!/usr/bin/env python3
"""
MushDrink · popup «Proyección vs real» de «Operativa restaurantes» (docs[3]): pedidos REALES de almuerzo y cena.

El bloque «Nº pedidos proyectados» del popup lee PVOL_SEM[código][dd/mm] = {al, ce, al_r, ce_r}. Las proyecciones
(al, ce) son fijas, pero el real (al_r, ce_r) se había cargado a mano hasta el 09/12 y la carga diaria no lo
actualizaba, así que desde el 10/12 el popup salía sin real.

Este parche añade pvolFill(), que antes de abrir el popup recalcula al_r / ce_r desde HTAVG (pedidos entregados por
hora de solicitud, que sí actualiza mushdrink_dia.py cada día):
  · almuerzo = pedidos solicitados de 13:00 a 15:59 · cena = de 20:00 a 22:59
  · mismos valores que ya había cargados (comprobado el 08/12 y 09/12) y mismos para restaurantes sin proyección
    (entonces el popup muestra solo el real).
  · solo las últimas 45 fechas de HTAVG, para no inflar PVOL_SEM.

Además corrige que, cuando el restaurante tiene proyección por franja de 30 min, el popup no vaciaba su contenido y
arrastraba el bloque del restaurante abierto antes.

Idempotente (marca PVOL_REAL_V1). Lo llama mushdrink_dia.py al final; también se puede lanzar solo:
    python3 automatizacion/mushdrink_pvol_real.py [mushdrink/index.html]
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MARCA = '/*PVOL_REAL_V1*/'

ANCLA_FN = 'function proyOpen(title, code, fecha, name){'
ANCLA_RESET = 'return;}  _showPvol(bd,code,fecha,franjas);'

FN = MARCA + r"""
function pvolFill(){
  try{
    if(typeof PVOL_SEM==='undefined'||typeof HTAVG==='undefined'||!HTAVG||!HTAVG.H) return;
    const ok=new Set((HTAVG.dates||[]).slice(-45));
    for(const c of Object.keys(HTAVG.H)){
      const per=HTAVG.H[c];
      for(const f of Object.keys(per)){
        if(!ok.has(f)) continue;
        const a=per[f]; if(!a||!a.length) continue;
        let al=0, ce=0;
        for(let i=0;i+3<a.length;i+=4){ const h=a[i]; if(h>=13&&h<16) al+=a[i+1]; else if(h>=20&&h<23) ce+=a[i+1]; }
        const dm=f.slice(8)+'/'+f.slice(5,7);
        const m=PVOL_SEM[c]||(PVOL_SEM[c]={});
        const e=m[dm]||(m[dm]={});
        e.al_r=al; e.ce_r=ce;
      }
    }
  }catch(err){}
}
"""


def parchea(doc):
    """Devuelve (doc, estado) con estado 'ok' | 'ya' | 'sin_ancla'."""
    if MARCA in doc:
        return doc, 'ya'
    if ANCLA_FN not in doc or ANCLA_RESET not in doc or 'PVOL_SEM' not in doc:
        return doc, 'sin_ancla'
    doc = doc.replace(ANCLA_FN, FN + ANCLA_FN + ' pvolFill();', 1)
    doc = doc.replace(ANCLA_RESET, "return;}  bd.innerHTML='';_showPvol(bd,code,fecha,franjas);", 1)
    return doc, 'ok'


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'mushdrink', 'index.html')
    h = open(p, encoding='utf-8').read()
    i0 = h.index('const DOCS=') + len('const DOCS=')
    docs, e0 = json.JSONDecoder().raw_decode(h[i0:])

    docs[3], estado = parchea(docs[3])
    if estado == 'ok':
        body = "[" + ",\n".join(json.dumps(x, ensure_ascii=False).replace('</', '<\\/') for x in docs) + "]"
        open(p, 'w', encoding='utf-8').write(h[:i0] + body + h[i0 + e0:])
    msg = {'ok': 'real de almuerzo/cena desde HTAVG aplicado', 'ya': 'ya aplicado (sin cambios)',
           'sin_ancla': 'AVISO: no se encontró el popup en doc3; no se toca nada'}[estado]
    print(f'mushdrink_pvol_real: {msg}')


if __name__ == '__main__':
    main()
