# Pestaña «Ajustes de Capacidad» (panel MushDrink · Planificación)

Archivos:
- `plantilla_ajustes_capacidad.html` — la pestaña (filtros por semana, fecha, coordinador y marca; botón «Descargar Excel»).
- `cap25.json` — riders y % >45 min por restaurante, día y tramo de dic-2025 / 1–7 ene-2026.
- `instalar_ajustes_capacidad.py` — añade o actualiza la pestaña en `mushdrink/index.html` (al final, sin mover las demás).
- `generar_cap25.py` — regenera `cap25.json` con nuevos Excel de pedidos (p. ej. el resto de enero de 2026).
- `ajustes_capacidad.yml` — flujo de GitHub Actions; va en `.github/workflows/`.

Publicación: el flujo se ejecuta al subir estos archivos, después de cada «MushDrink · día de ayer»
y cada vez que cambia `mushdrink/index.html`, así la pestaña no se pierde aunque se regenere el panel.

Añadir más datos del año anterior:
    python3 automatizacion/ajustes_capacidad/generar_cap25.py BK_Diciembre_2025.xlsx PLK_1-_31_DICIEMBRE_2025.xlsx BK_PLK_Enero_2026.xlsx
y subir el `cap25.json` nuevo a esta carpeta en GitHub.
