#!/usr/bin/env python3
"""
mushdrink_remove_forecast_cols.py
Elimina las columnas en blanco Forecast (fc), Desviación (dev),
Forecast Pico (fcPeak) y Desv. pico (devPeak) del doc3 (Operativa restaurantes).
Idempotente: si ya están eliminadas, no hace nada.
"""
import sys, os, re, json

HTML = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(__file__), '../../mushdrink-datos/mushdrink/index.html')

MARCA   = '/*__RM_FC_COLS__*/'
VERSION = 'RM_FC_COLS_V1'

# ── helpers ────────────────────────────────────────────────────────────────

def load_docs(html: str):
    i0 = html.index('const DOCS=') + len('const DOCS=')
    docs, end = json.JSONDecoder().raw_decode(html[i0:])
    return docs, i0, end

def save_docs(html: str, i0: int, end: int, docs):
    new_json = json.dumps(docs, ensure_ascii=False, separators=(',', ':'))
    return html[:i0] + new_json + html[i0 + end:]

# ── patching doc3 ──────────────────────────────────────────────────────────

def patch_doc3(d3: str) -> str:
    """Modifica el HTML de doc3: elimina COLS y TDs de fc/dev/fcPeak/devPeak."""

    if MARCA in d3:
        print(f'[mushdrink_remove_forecast_cols] doc3 ya parcheado ({VERSION}), nada que hacer.')
        return d3

    new_d3 = d3

    # ── 1. COLS array ──────────────────────────────────────────────────────
    # Eliminar cada objeto {k:'KEY',...} del array COLS
    keys_to_remove = ['fc', 'dev', 'fcPeak', 'devPeak']
    for key in keys_to_remove:
        # Patrón: coma + espacio + {k:'key'...} (con coma previa, caso más común)
        pat = r",\s*\{k:'" + re.escape(key) + r"'[^}]*\}"
        m = re.search(pat, new_d3)
        if m:
            new_d3 = new_d3[:m.start()] + new_d3[m.end():]
            print(f'  COLS: eliminado k="{key}"')
        else:
            # sin coma previa (si fuera el primero)
            pat2 = r"\{k:'" + re.escape(key) + r"'[^}]*\},?\s*"
            m2 = re.search(pat2, new_d3)
            if m2:
                new_d3 = new_d3[:m2.start()] + new_d3[m2.end():]
                print(f'  COLS: eliminado k="{key}" (sin coma previa)')
            else:
                print(f'  COLS: k="{key}" no encontrado (ya eliminado?)')

    # ── 2. const devcls ────────────────────────────────────────────────────
    # Eliminar: \n    const devcls=r.dev>0?'pos':r.dev<0?'neg':'zero';
    devcls_needle = "\n    const devcls=r.dev>0?'pos':r.dev<0?'neg':'zero';"
    if devcls_needle in new_d3:
        new_d3 = new_d3.replace(devcls_needle, '', 1)
        print('  JS: eliminado const devcls')
    else:
        print('  JS: const devcls no encontrado')

    # ── 3. TDs de las 4 columnas ───────────────────────────────────────────

    # TD fc: `\n      `<td class="sep">${int(r.fc)}</td>`+`
    fc_needle = '\n      `<td class="sep">${int(r.fc)}</td>`+'
    if fc_needle in new_d3:
        new_d3 = new_d3.replace(fc_needle, '', 1)
        print('  TD: eliminado r.fc')
    else:
        print('  TD: r.fc no encontrado')

    # TD dev: `\n      `<td class="${devcls}">${r.dev>0?'+':''}${int(r.dev)}</td>`+`
    dev_needle = '\n      `<td class="${devcls}">${r.dev>0?\'+\':\'\'}${int(r.dev)}</td>`+'
    if dev_needle in new_d3:
        new_d3 = new_d3.replace(dev_needle, '', 1)
        print('  TD: eliminado r.dev')
    else:
        print('  TD: r.dev no encontrado')

    # TD fcPeak: `\n      `<td>${r.fcPeak==null?'—':int(r.fcPeak)}</td>`+`
    fcpeak_needle = "\n      `<td>${r.fcPeak==null?'—':int(r.fcPeak)}</td>`+"
    if fcpeak_needle in new_d3:
        new_d3 = new_d3.replace(fcpeak_needle, '', 1)
        print('  TD: eliminado r.fcPeak')
    else:
        print('  TD: r.fcPeak no encontrado')

    # TD devPeak: buscar con regex (contiene comillas mixtas)
    pat_devpeak = (
        r"\n      `<td class=\"\$\{r\.devPeak==null\?'':r\.devPeak>0\?'pos':r\.devPeak<0\?'neg':'zero'\}\">"
        r"\$\{r\.devPeak==null\?'—':\(r\.devPeak>0\?\+'':''\)\+int\(r\.devPeak\)\}</td>`\+"
    )
    # Versión literal más segura:
    devpeak_needle = (
        "\n      `<td class=\"${r.devPeak==null?'':r.devPeak>0?'pos':r.devPeak<0?'neg':'zero'}\">"
        "${r.devPeak==null?'—':(r.devPeak>0?'+':'')+int(r.devPeak)}</td>`+"
    )
    if devpeak_needle in new_d3:
        new_d3 = new_d3.replace(devpeak_needle, '', 1)
        print('  TD: eliminado r.devPeak')
    else:
        print('  TD: r.devPeak no encontrado (buscando con regex)...')
        m = re.search(
            r"\n\s+`<td class=\"\$\{r\.devPeak[^`]+`\+",
            new_d3
        )
        if m:
            new_d3 = new_d3[:m.start()] + new_d3[m.end():]
            print('  TD: eliminado r.devPeak (regex)')
        else:
            print('  TD: r.devPeak no encontrado')

    # ── 4. Insertar marca de idempotencia ──────────────────────────────────
    first_const = new_d3.find('const ')
    if first_const >= 0:
        new_d3 = new_d3[:first_const] + MARCA + VERSION + '\n' + new_d3[first_const:]
        print(f'  Marca {VERSION} insertada')

    return new_d3


# ── main ───────────────────────────────────────────────────────────────────

def main():
    print(f'Leyendo {HTML} ...')
    html = open(HTML, encoding='utf-8').read()
    print(f'  Tamaño: {len(html):,} bytes')

    docs, i0, end = load_docs(html)
    d3_original = docs[3]
    print(f'  doc3: {len(d3_original):,} chars')

    d3_patched = patch_doc3(d3_original)

    if d3_patched == d3_original:
        print('Sin cambios.')
        return

    docs[3] = d3_patched
    html_new = save_docs(html, i0, end, docs)

    print(f'Escribiendo {HTML} ({len(html_new):,} bytes)...')
    open(HTML, 'w', encoding='utf-8').write(html_new)
    print('OK')


if __name__ == '__main__':
    main()
