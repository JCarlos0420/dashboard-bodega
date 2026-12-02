# Dashboard de resultados – Bodega Nancy y Belén

Dashboard en Python (Streamlit + Plotly) con los resultados de la propuesta de
mejora de la gestión operativa de Bodega Nancy y Belén (Carabayllo, Lima, 2026).
Curso: Gestión Estratégica de Operaciones.

## Contenido

| Página | Qué muestra | Hoja del Excel |
|---|---|---|
| 1. Planteamiento | Problema, diagnóstico, objetivo general, los 5 objetivos (motivo, causa, indicador, herramienta, artículo, As-Is/To-Be/estándar, conclusión y recomendación) | PLANTEAMIENTO |
| 2. Flujo integrado | Diagrama BPMN del proceso (con zoom y descarga), integración y coherencia de cada herramienta, documentos del flujo | Flujo integrado |
| 3. Resumen | ERI, VAN, B/C, TIR, recuperación y secuencia de herramientas | Resultados-Indicadores, Flujo Caja |
| 4. As-Is vs To-Be vs Estándar | Gráfico por indicador e impacto económico anual | Resultados-Indicadores |
| 5. Semaforización | Tablero de colores, conteo antes/después y reglas | SEMAFORIZACIÓN |
| 6. Flujo de caja | Flujo mensual, acumulado descontado, costos e inversión | Flujo Caja |

Orden de aplicación de las herramientas:
1. CLASIFICAR (Análisis ABC, O.E 4) → 2. ORDENAR (5S y control visual, O.E 5) →
3. REGISTRAR (Kardex en Excel, O.E 3) → 4. REPONER (ROP + stock de seguridad, O.E 1) →
5. CONTROLAR (Conteo cíclico + tablero, O.E 2)

## Estructura

```
dashboard_bodega/
├── .streamlit/config.toml   tema visual
├── data/Esquema_Proyecto_Final.xlsx
├── src/
│   ├── carga_datos.py       lee las hojas de resultados del Excel
│   ├── semaforo.py          reglas Verde / Amarillo / Rojo
│   └── graficos.py          gráficos Plotly
├── app.py                   dashboard (4 páginas)
└── requirements.txt
```

## Cómo ejecutarlo

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
python -m pip install -r requirements.txt
streamlit run app.py
```

Si se modifica el Excel: guardarlo en Microsoft Excel y pulsar
"Recargar datos del Excel" en el menú lateral del dashboard.
