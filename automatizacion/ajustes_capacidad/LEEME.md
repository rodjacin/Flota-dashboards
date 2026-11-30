# Pestaña «Ajustes de Capacidad» y ajustes del panel MushDrink

Se aplican solos en cada publicación (paso «Pestaña Ajustes de Capacidad» de «Publicar en Cloudflare»):
- `plantilla_ajustes_capacidad.html` — pestaña Planificación › Ajustes de Capacidad (almuerzo, cena y Late Night 02:00–04:00 para los LN).
- `cap25.json` — riders (MushDrink o flota fija, sin Uber Direct) y % >45 min por restaurante, día y tramo de dic-2025 / 1–7 ene-2026.
- `stacking_2min.html` — gráfica de stacking (< 2 min entre primer y último En camino) en «Agrupación de pedidos».
- `instalar_ajustes_capacidad.py` — añade todo lo anterior y ajusta el aviso desde HD (solo pedidos > 6 min con cupo libre de riders)
  en «Operativa restaurantes» y «Proyección vs mes anterior».
- `generar_cap25.py` — regenera `cap25.json` con nuevos Excel de pedidos.
