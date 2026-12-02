"""Regenera cap25.json (riders, % >45 min y tiempo medio de entrega por restaurante, día y tramo del año anterior)
a partir de los Excel de pedidos (mismo formato que BK_Diciembre_2025.xlsx).

Uso: python3 automatizacion/ajustes_capacidad/generar_cap25.py fichero1.xlsx fichero2.xlsx ...
Se leen todas las hojas de cada fichero. Tramos: almuerzo 13:00–16:00 y cena 20:00–23:00 (hora de confirmación).
- Pedidos: todos los del tramo.
- Riders: riders distintos de MushDrink (MUD…) que entregaron. Si el restaurante no tuvo riders de MushDrink en
  todo el periodo, riders de su flota fija (KAIXO, Catcher, DENEB, WEGO o propios). Nunca Uber Direct, ni
  «Motorista Uber Eats/Glovo», ni pedidos cancelados.
- % >45 min: sobre los pedidos entregados por esos riders, sin programados (tiempo total del pedido > 45 min).
- Tiempo medio de entrega (segundos): media del tiempo total del pedido de los pedidos entregados por esos riders,
  sin programados, con tiempo válido. Se guarda en v[6] (almuerzo) y v[7] (cena); null si no hay datos.
"""
import datetime as dt, json, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))


def segs(t):
    if isinstance(t, dt.time): return t.hour * 3600 + t.minute * 60 + t.second
    if isinstance(t, pd.Timedelta): return t.total_seconds()
    try:
        h, m, s = str(t).split(':'); return int(h) * 3600 + int(m) * 60 + float(s)
    except Exception: return np.nan


def flota(r):
    u = r.upper()
    if u.startswith('MUD'): return 'MushDrink'
    if u.startswith('KXO'): return 'KAIXO'
    if u.startswith('WEG'): return 'WEGO'
    if u.startswith('DNB'): return 'DENEB'
    if '3PL' in u: return r.split(' - ')[0].strip('- ').strip()
    return 'riders propios'


def main(files):
    dfs = [d for f in files for d in pd.read_excel(f, sheet_name=None).values()]
    df = pd.concat(dfs, ignore_index=True).drop_duplicates('Id')
    rep = df['Repartidor'].fillna('').astype(str).str.strip()
    mud = rep.str.upper().str.startswith('MUD')
    excl = rep.str.startswith('Motorista') | rep.isin(['', 'None', 'nan']) | rep.str.contains('Uber Direct', case=False)
    canc = df['Fallo de Entrega'].astype(str).str.startswith(('Cancel', 'No tramitado'))
    prog = df['Programado'].astype(str).str.lower().eq('si')
    h = df['Confirmado'].dt.hour
    tr = pd.Series(np.where((h >= 13) & (h < 16), 0, np.where((h >= 20) & (h < 23), 3, -1)), index=df.index)
    x = df.assign(rep=rep, mud=mud, excl=excl, canc=canc, prog=prog, tt=df['Tiempo total del pedido'].map(segs), tr=tr,
                  f=df['Confirmado'].dt.strftime('%Y-%m-%d'), c=df['Código'].astype(int))
    codes_mud = set(x.loc[x.mud & ~x.canc, 'c'])
    x['cuenta'] = np.where(x.c.isin(codes_mud), x.mud, ~x.excl) & ~x.canc
    F = {str(c): 'MushDrink' if c in codes_mud else ', '.join(sorted(set(g.rep.map(flota))))
         for c, g in x[x.cuenta].groupby('c')}
    D = {}
    for (c, f, o), g in x[x.tr >= 0].groupby(['c', 'f', 'tr']):
        if str(c) not in F: continue
        v = D.setdefault(f, {}).setdefault(str(c), [0, 0, None, 0, 0, None, None, None]); o = int(o)
        m = g[g.cuenta]; e = m[~m.prog & m.tt.notna()]
        v[o] = int(len(g)); v[o + 1] = int(m.rep.nunique())
        v[o + 2] = round(float((e.tt > 2700).mean()), 4) if len(e) else None
        # tiempo medio de entrega en segundos (índices 6 y 7 para almuerzo y cena)
        avg_idx = 6 + (o // 3)  # o=0 → idx 6 (almuerzo), o=3 → idx 7 (cena)
        v[avg_idx] = round(float(e.tt.mean()), 1) if len(e) else None
    out = {'dates': sorted(D), 'D': D, 'F': F, 'src': ' · '.join(os.path.basename(f) for f in files),
           'gen': dt.date.today().isoformat()}
    p = os.path.join(HERE, 'cap25.json')
    open(p, 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False, separators=(',', ':')))
    print(f'cap25.json: {out["dates"][0]} → {out["dates"][-1]} ({len(out["dates"])} días) · {len(F)} restaurantes')


if __name__ == '__main__':
    if len(sys.argv) < 2: sys.exit(__doc__)
    main(sys.argv[1:])
