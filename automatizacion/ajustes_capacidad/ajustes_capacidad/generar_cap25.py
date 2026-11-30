"""Regenera cap25.json (riders y % >45 min por restaurante, día y tramo del año anterior)
a partir de los Excel de pedidos (mismo formato que BK_Diciembre_2025.xlsx).

Uso: python3 automatizacion/ajustes_capacidad/generar_cap25.py fichero1.xlsx fichero2.xlsx ...
Se leen todas las hojas de cada fichero. Tramos: almuerzo 13:00–16:00 y cena 20:00–23:00 (hora de confirmación).
- Pedidos: todos los del tramo.
- Riders: riders distintos que entregaron (sin «Motorista Uber Eats/Glovo» ni cancelados).
- % >45 min: sobre esos pedidos, sin programados (tiempo total del pedido > 45 min).
"""
import datetime as dt, json, os, sys
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))


def segs(t):
    if isinstance(t, dt.time): return t.hour * 3600 + t.minute * 60 + t.second
    if isinstance(t, pd.Timedelta): return t.total_seconds()
    try:
        h, m, s = str(t).split(':'); return int(h) * 3600 + int(m) * 60 + float(s)
    except Exception: return None


def main(files):
    dfs = [d for f in files for d in pd.read_excel(f, sheet_name=None).values()]
    df = pd.concat(dfs, ignore_index=True).drop_duplicates('Id')
    rep = df['Repartidor'].fillna('').astype(str).str.strip()
    agg = rep.str.startswith('Motorista') | rep.isin(['', 'None', 'nan'])
    canc = df['Fallo de Entrega'].astype(str).str.startswith(('Cancel', 'No tramitado'))
    prog = df['Programado'].astype(str).str.lower().eq('si')
    tt = df['Tiempo total del pedido'].map(segs)
    h = df['Confirmado'].dt.hour
    tramo = pd.Series(None, index=df.index, dtype=object)
    tramo[(h >= 13) & (h < 16)] = 0; tramo[(h >= 20) & (h < 23)] = 3
    D = {}
    for (c, f, o), g in df.assign(rep=rep, agg=agg, canc=canc, prog=prog, tt=tt, tramo=tramo,
                                  f=df['Confirmado'].dt.strftime('%Y-%m-%d'))[tramo.notna()].groupby(['Código', 'f', 'tramo']):
        v = D.setdefault(f, {}).setdefault(str(int(c)), [0, 0, None, 0, 0, None]); o = int(o)
        fl = g[~g['agg'] & ~g['canc']]; e = fl[~fl['prog'] & fl['tt'].notna()]
        v[o] = int(len(g)); v[o + 1] = int(fl['rep'].nunique())
        v[o + 2] = round(float((e['tt'] > 2700).mean()), 4) if len(e) else None
    out = {'dates': sorted(D), 'D': D, 'src': ' · '.join(os.path.basename(f) for f in files),
           'gen': dt.date.today().isoformat()}
    p = os.path.join(HERE, 'cap25.json')
    open(p, 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False, separators=(',', ':')))
    print(f'cap25.json: {out["dates"][0]} → {out["dates"][-1]} ({len(out["dates"])} días)')


if __name__ == '__main__':
    if len(sys.argv) < 2: sys.exit(__doc__)
    main(sys.argv[1:])
