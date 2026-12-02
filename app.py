"""
app.py
------
Dashboard de Bodega Nancy y Belen.

Pagina 1: PLANTEAMIENTO (matriz del trabajo)
Pagina 2: FLUJO INTEGRADO (diagrama del proceso + integracion de herramientas)
Pagina 3: RESUMEN (tarjetas KPI y secuencia de herramientas)
Pagina 4: AS-IS vs TO-BE vs ESTANDAR (graficos)
Pagina 5: SEMAFORIZACION
Pagina 6: FLUJO DE CAJA (VAN, TIR, B/C)

Orden de las herramientas: 1. CLASIFICAR (ABC) -> 2. ORDENAR (5S) ->
3. REGISTRAR (Kardex) -> 4. REPONER (ROP + SS) -> 5. CONTROLAR (conteo cíclico).

Como ejecutarlo (desde la carpeta dashboard_bodega, con el .venv activo):
    streamlit run app.py
"""

import base64
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

# Permite importar los modulos que estan dentro de la carpeta src/
sys.path.append(str(Path(__file__).resolve().parent / "src"))

from carga_datos import cargar_todo  # noqa: E402
from semaforo import COLORES, aplicar_semaforo, resumen_semaforo  # noqa: E402
from graficos import (  # noqa: E402
    grafico_conteo_semaforo,
    grafico_costos,
    grafico_flujo,
    grafico_impacto,
    grafico_indicador,
    grafico_semaforo,
)
from semaforo import INTERPRETACION  # noqa: E402


# ---------------------------------------------------------------------------
# 1. CONFIGURACION DE LA PAGINA
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Dashboard – Bodega Nancy y Belén",
    page_icon="📊",
    layout="wide",
)


# ---------------------------------------------------------------------------
# 2. CARGA DE DATOS (se guarda en cache para que el dashboard sea rapido)
# ---------------------------------------------------------------------------
@st.cache_data
def obtener_datos():
    datos = cargar_todo()
    datos["resultados"] = aplicar_semaforo(datos["resultados"])
    return datos


# ---------------------------------------------------------------------------
# 3. FUNCIONES DE FORMATO
# ---------------------------------------------------------------------------
def pct(x: float, decimales: int = 1) -> str:
    return f"{x * 100:.{decimales}f} %"


def soles(x: float) -> str:
    signo = "-" if x < 0 else ""
    return f"{signo}S/ {abs(x):,.2f}"


def etiqueta_semaforo(color: str) -> str:
    return f"{COLORES[color]['icono']} {color}"


def mostrar_decision(eco: dict) -> None:
    if eco["viable"]:
        st.success(eco["decision"], icon="✅")
    else:
        st.error(eco["decision"], icon="⛔")


def mostrar_secuencia(objetivos: pd.DataFrame) -> None:
    """Cinco tarjetas en fila: 1. CLASIFICAR -> ... -> 5. CONTROLAR."""
    columnas = st.columns(len(objetivos))
    for col, (_, f) in zip(columnas, objetivos.iterrows()):
        with col:
            with st.container(border=True):
                st.markdown(f"**{f['etapa']}**")
                st.caption(f"{f['herramienta']} · {f['objetivo']}")
                st.markdown(
                    f"{pct(f['as_is'])} → **{pct(f['to_be'])}**  \n"
                    f"{etiqueta_semaforo(f['semaforo_to_be'])}"
                )


# ---------------------------------------------------------------------------
# 4. PAGINA 1: RESUMEN
# ---------------------------------------------------------------------------
def pagina_resumen(datos: dict) -> None:
    res = datos["resultados"]
    eco = datos["flujo_caja"]["indicadores"]
    total = datos["total"]
    eri = res[res["codigo"] == "ERI"].iloc[0]

    st.subheader("Problema principal: exactitud del registro de inventarios (ERI)")

    c1, c2, c3 = st.columns(3)
    with c1:
        with st.container(border=True):
            st.metric("ERI antes (As-Is)", pct(eri["as_is"]))
            st.caption(f"{etiqueta_semaforo(eri['semaforo_as_is'])} · {eri['tipo_dato_as_is']}")
    with c2:
        with st.container(border=True):
            st.metric(
                "ERI después (To-Be)",
                pct(eri["to_be"]),
                delta=f"{eri['mejora_pts']:+.1f} pts",
            )
            st.caption(f"{etiqueta_semaforo(eri['semaforo_to_be'])} · {eri['tipo_dato_to_be']}")
    with c3:
        with st.container(border=True):
            st.metric("Estándar (meta)", pct(eri["estandar"], 0))
            st.caption("Referencia: Brooks y Wilson (2012)")

    st.subheader("Evaluación económica de la propuesta (12 meses)")

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        with st.container(border=True):
            st.metric("VAN", soles(eco["van"]))
            st.caption("Viable si VAN > 0")
    with k2:
        with st.container(border=True):
            st.metric("Beneficio / Costo", f"{eco['bc']:.2f}")
            st.caption("Viable si B/C > 1")
    with k3:
        with st.container(border=True):
            st.metric("TIR mensual", pct(eco["tir_mensual"], 2))
            st.caption(f"COK mensual: {pct(eco['cok_mensual'], 2)}")
    with k4:
        with st.container(border=True):
            st.metric("Recuperación", f"Mes {eco['recuperacion_mes']}")
            st.caption("Flujo descontado acumulado > 0")

    m1, m2, m3 = st.columns(3)
    with m1:
        with st.container(border=True):
            st.metric(
                "Ahorro anual por menores pérdidas",
                soles(total["ahorro"]),
                delta=f"Impacto {soles(total['impacto_antes'])} → {soles(total['impacto_despues'])}",
                delta_color="off",
            )
    with m2:
        with st.container(border=True):
            st.metric("Inversión inicial", soles(eco["inversion_total"]))
    with m3:
        with st.container(border=True):
            st.metric("Costo operativo anual", soles(eco["costo_operativo_anual"]))

    mostrar_decision(eco)

    # --- Secuencia de aplicacion de las herramientas -----------------------
    st.subheader("Secuencia de aplicación de las herramientas")
    objetivos = res[res["codigo"] != "ERI"]
    mostrar_secuencia(objetivos)

    # --- Tabla resumen de los 5 objetivos ---------------------------------
    st.subheader("Resumen de los 5 objetivos específicos")

    tabla = pd.DataFrame({
        "Etapa": objetivos["etapa"],
        "Objetivo": objetivos["objetivo"],
        "Herramienta": objetivos["herramienta"],
        "Indicador": objetivos["indicador"],
        "As-Is": objetivos["as_is"].map(pct),
        "To-Be": objetivos["to_be"].map(pct),
        "Estándar": objetivos["estandar"].map(lambda x: pct(x, 0)),
        "Semáforo To-Be": objetivos["semaforo_to_be"].map(etiqueta_semaforo),
        "Tipo de dato To-Be": objetivos["tipo_dato_to_be"],
    })
    st.dataframe(tabla, hide_index=True)

    # Conteo del semaforo (antes vs despues)
    r = resumen_semaforo(res)
    s1, s2 = st.columns(2)
    with s1:
        st.markdown("**Semáforo As-Is (antes)**  \n" + "  ·  ".join(
            f"{COLORES[c]['icono']} {n}" for c, n in zip(r["color"], r["as_is"])))
    with s2:
        st.markdown("**Semáforo To-Be (después)**  \n" + "  ·  ".join(
            f"{COLORES[c]['icono']} {n}" for c, n in zip(r["color"], r["to_be"])))


# ---------------------------------------------------------------------------
# 4b. PAGINA 2: AS-IS vs TO-BE vs ESTANDAR  (Paso 5)
# ---------------------------------------------------------------------------
def pagina_comparacion(datos: dict) -> None:
    res = datos["resultados"]

    st.subheader("Situación actual (As-Is) vs propuesta (To-Be) vs estándar")
    st.caption(
        "Barra gris = antes de la propuesta. Barra de color = después, pintada "
        "con su semáforo. Línea punteada = estándar o meta del indicador."
    )

    # Graficos en una cuadricula de 3 columnas (6 indicadores = 2 filas)
    columnas = st.columns(3)
    for i, (_, f) in enumerate(res.iterrows()):
        with columnas[i % 3]:
            with st.container(border=True):
                st.plotly_chart(grafico_indicador(f), key=f"graf_{f['codigo']}")
                nota = f"{etiqueta_semaforo(f['semaforo_to_be'])} · {f['tipo_dato_to_be']}"
                if f["brecha_to_be_pts"] > 0:
                    nota += f" · faltan {f['brecha_to_be_pts']:.1f} pts para la meta"
                st.caption(nota)

    # Grafico de impacto economico
    st.subheader("Impacto económico anual: antes vs después")
    with st.container(border=True):
        st.plotly_chart(grafico_impacto(res), key="graf_impacto")
    total = datos["total"]
    st.caption(
        f"Pérdida anual total: {soles(total['impacto_antes'])} → "
        f"{soles(total['impacto_despues'])} (variación {total['variacion_texto']}). "
        "Supuesto del equipo: el impacto del problema se reparte en partes "
        "iguales entre los 5 objetivos."
    )

    # Tabla de detalle
    with st.expander("Ver tabla de detalle"):
        detalle = pd.DataFrame({
            "Indicador": res["nombre_corto"],
            "Sentido": res["sentido"] + " es mejor",
            "As-Is": res["as_is"].map(pct),
            "To-Be": res["to_be"].map(pct),
            "Estándar": res["estandar"].map(lambda x: pct(x, 0)),
            "Mejora (pts)": res["mejora_pts"].round(1),
            "Variación": res["variacion_texto"],
            "Dato As-Is": res["tipo_dato_as_is"],
            "Dato To-Be": res["tipo_dato_to_be"],
        })
        st.dataframe(detalle, hide_index=True)


# ---------------------------------------------------------------------------
# 4c. PAGINA 3: SEMAFORIZACION  (Paso 6)
# ---------------------------------------------------------------------------
def pagina_semaforo(datos: dict) -> None:
    res = datos["resultados"]
    resumen = resumen_semaforo(res)

    st.subheader("Semaforización de indicadores")

    # Tarjetas con el conteo To-Be
    c1, c2, c3 = st.columns(3)
    for col, color in zip([c1, c2, c3], ["Verde", "Amarillo", "Rojo"]):
        fila = resumen[resumen["color"] == color].iloc[0]
        with col:
            with st.container(border=True):
                st.metric(
                    f"{COLORES[color]['icono']} {color} (To-Be)",
                    int(fila["to_be"]),
                    delta=f"{int(fila['to_be'] - fila['as_is']):+d} vs As-Is",
                    delta_color="normal" if color == "Verde" else "inverse",
                )
                st.caption(INTERPRETACION[color])

    izq, der = st.columns([3, 2])
    with izq:
        with st.container(border=True):
            st.plotly_chart(grafico_semaforo(res), key="graf_semaforo")
    with der:
        with st.container(border=True):
            st.plotly_chart(grafico_conteo_semaforo(resumen), key="graf_conteo")
        st.markdown("**Indicadores que no llegan a verde:**")
        pendientes = res[res["semaforo_to_be"] != "Verde"]
        if pendientes.empty:
            st.write("Todos los indicadores cumplen su meta. ✅")
        for _, f in pendientes.iterrows():
            st.markdown(
                f"- {COLORES[f['semaforo_to_be']]['icono']} **{f['etiqueta']}** "
                f"({f['herramienta']}): "
                f"{pct(f['to_be'])} frente a la meta de {pct(f['meta'], 0)} "
                f"(faltan {f['brecha_to_be_pts']:.1f} pts). Dato: {f['tipo_dato_to_be']}."
            )

    # Reglas del semaforo (las mismas de la hoja SEMAFORIZACIÓN)
    with st.expander("Ver reglas del semáforo (parámetros definidos por la empresa)"):
        reglas = []
        for _, f in res.iterrows():
            m, r = pct(f["meta"], 0), pct(f["limite_rojo"], 0)
            if f["sentido"] == "Mayor":
                verde, amarillo, rojo = f">= {m}", f">= {r} y < {m}", f"< {r}"
            else:
                verde, amarillo, rojo = f"<= {m}", f"> {m} y <= {r}", f"> {r}"
            reglas.append({
                "Etapa / indicador": f["etiqueta"],
                "Sentido": f["sentido"] + " es mejor",
                "🟢 Verde": verde,
                "🟡 Amarillo": amarillo,
                "🔴 Rojo": rojo,
            })
        st.dataframe(pd.DataFrame(reglas), hide_index=True)


# ---------------------------------------------------------------------------
# 4d. PAGINA 4: FLUJO DE CAJA  (Paso 7)
# ---------------------------------------------------------------------------
def pagina_flujo(datos: dict) -> None:
    fc = datos["flujo_caja"]
    eco = fc["indicadores"]
    flujo = fc["flujo"]

    st.subheader("Flujo de caja de la propuesta (12 meses)")

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        with st.container(border=True):
            st.metric("VAN", soles(eco["van"]))
    with k2:
        with st.container(border=True):
            st.metric("TIR mensual", pct(eco["tir_mensual"], 2))
    with k3:
        with st.container(border=True):
            st.metric("B/C", f"{eco['bc']:.2f}")
    with k4:
        with st.container(border=True):
            st.metric("Recuperación", f"Mes {eco['recuperacion_mes']}")

    with st.container(border=True):
        st.plotly_chart(grafico_flujo(flujo), key="graf_flujo")
    st.caption(
        f"El mes 0 es la inversión ({soles(eco['inversion_total'])}). En el mes 1 el "
        "ahorro llega al 50 % porque las herramientas se están implementando. "
        f"La línea azul cruza el cero en el mes {eco['recuperacion_mes']}: ahí se "
        "recupera la inversión."
    )

    izq, der = st.columns(2)
    with izq:
        with st.container(border=True):
            st.plotly_chart(grafico_costos(fc["costos"]), key="graf_costos")
    with der:
        st.markdown("**Inversión inicial (mes 0)**")
        inv = fc["inversion"].copy()
        inv["monto"] = inv["monto"].map(soles)
        st.dataframe(inv[["etapa", "concepto", "monto"]].rename(
            columns={"etapa": "Etapa", "concepto": "Concepto", "monto": "Monto"}),
            hide_index=True)
        st.markdown(f"**Total inversión:** {soles(eco['inversion_total'])}  \n"
                    f"**Costo operativo anual:** {soles(eco['costo_operativo_anual'])}  \n"
                    f"**COK anual:** {pct(eco['cok_anual'], 0)}")

    mostrar_decision(eco)

    with st.expander("Ver flujo de caja mes a mes"):
        tabla = flujo.rename(columns={
            "mes": "Mes",
            "ahorro": "(+) Ahorro",
            "costos_operativos": "(−) Costos operativos",
            "inversion": "(−) Inversión",
            "flujo_neto": "Flujo neto",
            "flujo_acumulado": "Acumulado",
            "flujo_descontado": "Descontado",
            "descontado_acumulado": "Descontado acumulado",
        }).set_index("Mes").T.round(2)
        st.dataframe(tabla)

    with st.expander("Ver supuestos del flujo de caja"):
        sup = fc["supuestos"].rename(
            columns={"concepto": "Concepto", "monto": "Valor", "fuente": "Fuente / supuesto"})
        sup["Valor"] = sup["Valor"].map(
            lambda v: (f"{v:,.0f}" if float(v).is_integer() else f"{v:,.4f}")
            if isinstance(v, (int, float)) else str(v))
        st.dataframe(sup, hide_index=True)


# ---------------------------------------------------------------------------
# 4e. PAGINA: PLANTEAMIENTO (hoja PLANTEAMIENTO del Excel)
# ---------------------------------------------------------------------------
def _tarjeta_texto(titulo: str, texto: str) -> None:
    with st.container(border=True):
        st.caption(titulo)
        st.markdown(texto if texto else "—")


def pagina_planteamiento(datos: dict) -> None:
    plan = datos.get("planteamiento")
    if not plan:
        st.warning("No se encontró la hoja PLANTEAMIENTO en el Excel.")
        return
    g = plan["general"]
    obj = plan["objetivos"]

    st.subheader("Planteamiento del trabajo final")
    st.markdown(f"#### {g['problema_titulo']}")

    # --- Problema, variable, objetivo general y sistema ---
    c1, c2 = st.columns(2)
    with c1:
        _tarjeta_texto("Problema", g["problema"])
        _tarjeta_texto("Objetivo general", g["objetivo_general"])
    with c2:
        _tarjeta_texto("Variable / indicador principal", g["variable"])
        _tarjeta_texto("Herramienta general (sistema propuesto)", g["sistema"])

    # --- Diagnostico ---
    st.markdown("##### Diagnóstico")
    d1, d2, d3, d4 = st.columns(4)
    with d1:
        with st.container(border=True):
            st.metric("ERI actual", pct(g["eri_valor"]) if g["eri_valor"] is not None else "—")
    with d2:
        with st.container(border=True):
            st.metric("Valor de referencia",
                      pct(g["valor_referencia"], 0) if g["valor_referencia"] is not None else "—")
            st.caption(g["fuente_referencia"])
    with d3:
        with st.container(border=True):
            st.metric("Brecha técnica",
                      f"{g['brecha'] * 100:.1f} pts" if g["brecha"] is not None else "—")
    with d4:
        with st.container(border=True):
            st.metric("Impacto económico anual",
                      soles(g["impacto_economico"]) if g["impacto_economico"] is not None else "—")
            if g["impacto_pct_facturacion"] is not None:
                extra = f"{pct(g['impacto_pct_facturacion'], 2)} de la facturación anual"
                if g["facturacion_anual"]:
                    extra += f" ({soles(g['facturacion_anual'])})"
                st.caption(extra)

    # --- Resultados del objetivo general ---
    st.markdown("##### Resultados del objetivo general (ERI) y evaluación económica")
    r1, r2, r3, r4, r5 = st.columns(5)
    with r1:
        _tarjeta_texto("As-Is", g["eri_as_is"])
    with r2:
        _tarjeta_texto("To-Be", g["eri_to_be"])
    with r3:
        _tarjeta_texto("Estándar", g["eri_estandar"])
    with r4:
        _tarjeta_texto("Pérdida As-Is", g["ee_as_is"])
    with r5:
        _tarjeta_texto("Pérdida To-Be", g["ee_to_be"])

    # --- Objetivos especificos en el orden de aplicacion ---
    st.markdown("##### Objetivos específicos (en el orden de aplicación)")
    if obj.empty:
        st.info("No se encontraron los bloques de objetivos en la hoja.")
    else:
        pestanas = st.tabs([f"{f['etapa']}" for _, f in obj.iterrows()])
        for pestana, (_, f) in zip(pestanas, obj.iterrows()):
            with pestana:
                st.markdown(f"**{f['etapa']} – {f['herramienta_corta']}** · {f['objetivo']}")
                izq, der = st.columns(2)
                with izq:
                    st.markdown("**Diagnóstico**")
                    _tarjeta_texto("Motivo (causa principal)", f["motivo"])
                    _tarjeta_texto("Causa raíz (secundaria)", f["causa_raiz"])
                    _tarjeta_texto("Indicador", f["indicador"])
                with der:
                    st.markdown("**Propuesta**")
                    _tarjeta_texto("Herramienta / metodología", f["herramienta"])
                    _tarjeta_texto("Objetivo específico", f["objetivo_especifico"])
                    _tarjeta_texto("Artículo de sustento",
                                   f["articulo"].replace("\n", "  \n"))
                a, b, c = st.columns(3)
                with a:
                    _tarjeta_texto("As-Is", f["as_is"])
                with b:
                    _tarjeta_texto("To-Be", f["to_be"])
                with c:
                    _tarjeta_texto("Estándar", f["estandar"])
                if f["ee_as_is"] or f["ee_to_be"] or f["otros_impactos"]:
                    e1, e2, e3 = st.columns(3)
                    with e1:
                        _tarjeta_texto("Evaluación económica As-Is", f["ee_as_is"])
                    with e2:
                        _tarjeta_texto("Evaluación económica To-Be", f["ee_to_be"])
                    with e3:
                        _tarjeta_texto("Otros impactos", f["otros_impactos"])
                st.info(f"**Conclusión:** {f['conclusion'] or '—'}")
                st.success(f"**Recomendación:** {f['recomendacion'] or '—'}")

    # --- Conclusion y recomendacion general ---
    st.markdown("##### Conclusión y recomendación general")
    cg, rg = st.columns(2)
    with cg:
        st.info(g["conclusion_general"] or "—")
    with rg:
        st.success(g["recomendacion_general"] or "—")

    if g["referencia_bibliografica"]:
        st.caption(f"Referencia del estándar: {g['referencia_bibliografica']}")

    # --- Matriz completa en tabla + descarga ---
    with st.expander("Ver la matriz completa en tabla"):
        if not obj.empty:
            matriz = obj.drop(columns=["orden", "herramienta_corta"]).rename(columns={
                "etapa": "Etapa", "objetivo": "Objetivo", "motivo": "Motivo",
                "causa_raiz": "Causa raíz", "indicador": "Indicador",
                "herramienta": "Herramienta", "objetivo_especifico": "Objetivo específico",
                "articulo": "Artículo", "as_is": "As-Is", "to_be": "To-Be",
                "estandar": "Estándar", "ee_as_is": "EE As-Is", "ee_to_be": "EE To-Be",
                "otros_impactos": "Otros impactos", "conclusion": "Conclusión",
                "recomendacion": "Recomendación",
            })
            st.dataframe(matriz, hide_index=True)
            st.download_button(
                "⬇️ Descargar matriz (CSV para Excel)",
                matriz.to_csv(index=False, sep=";").encode("utf-8-sig"),
                file_name="planteamiento_bodega.csv",
                mime="text/csv",
            )


# ---------------------------------------------------------------------------
# 4f. PAGINA: FLUJO INTEGRADO (diagrama del proceso + tablas)
# ---------------------------------------------------------------------------
ICONO_COHERENCIA = {
    "coherente": "🟢",
    "coherente con observación": "🟡",
    "parcial": "🟠",
}


def _icono_coherencia(texto: str) -> str:
    return ICONO_COHERENCIA.get(str(texto).strip().lower(), "⚪")


def mostrar_diagrama(imagen: bytes, extension: str, zoom: int) -> None:
    """Muestra la imagen dentro de un recuadro con desplazamiento y zoom."""
    b64 = base64.b64encode(imagen).decode()
    mime = "jpeg" if extension in ("jpg", "jpeg") else extension
    # Alto aproximado: ancho de la pagina (~1150 px) x zoom x proporcion de la imagen
    try:
        from io import BytesIO
        from PIL import Image
        ancho, alto = Image.open(BytesIO(imagen)).size
        proporcion = alto / ancho
    except Exception:
        proporcion = 0.25
    alto_px = int(min(1150 * zoom / 100 * proporcion + 30, 950))
    components.html(
        f"""
        <div style="overflow:auto; max-height:{alto_px - 6}px; border:3px solid #2a78d6;
                    border-radius:12px; background:#ffffff; padding:4px;">
          <img src="data:image/{mime};base64,{b64}"
               style="width:{zoom}%; max-width:none; display:block;"
               alt="Flujo de proceso integrado"/>
        </div>
        """,
        height=alto_px,
        scrolling=False,
    )


def pagina_flujo_integrado(datos: dict) -> None:
    fi = datos.get("flujo_integrado")
    if not fi:
        st.warning(
            "No se encontró la hoja **'Flujo integrado'** en el Excel que está leyendo "
            "el dashboard (data/Esquema_Proyecto_Final.xlsx). Probablemente es una "
            "versión anterior: reemplázalo por el Excel más reciente."
        )
        with st.expander("Ver las hojas que sí tiene el Excel cargado"):
            st.write(", ".join(datos.get("hojas_excel", [])))
        return

    st.subheader("Flujo de proceso integrado – Sistema de gestión de inventarios")
    st.caption(
        "1. CLASIFICAR (ABC) → 2. ORDENAR (5S) → 3. REGISTRAR (Kardex) → "
        "4. REPONER (ROP + SS) → 5. CONTROLAR (conteo cíclico + tablero)"
    )

    # --- 1. El grafico, destacado ------------------------------------------
    if fi["imagen"]:
        with st.container(border=True):
            st.markdown("### 🗺️ Diagrama del flujo integrado")
            z1, z2 = st.columns([3, 1])
            with z1:
                zoom = st.select_slider(
                    "Zoom del diagrama",
                    options=[100, 150, 200, 250, 300, 400],
                    value=100,
                    format_func=lambda v: f"{v} %",
                )
            with z2:
                st.download_button(
                    "⬇️ Descargar en alta resolución",
                    fi["imagen"],
                    file_name=f"flujo_integrado.{fi['extension']}",
                    mime=f"image/{fi['extension']}",
                )
            mostrar_diagrama(fi["imagen"], fi["extension"], zoom)
            st.caption(
                "Carriles: proveedor · encargado(a) de turno · encargado(a) de inventario · "
                "dueña / responsable de la bodega · responsable del proyecto. "
                "Sube el zoom y desplázate con la barra para leer cada tarea."
            )
    else:
        st.info("La hoja 'Flujo integrado' no tiene una imagen pegada.")

    # --- 2. Integracion de las herramientas ---------------------------------
    her = fi["herramientas"]
    if not her.empty:
        st.markdown("##### Cómo se integra cada herramienta en el sistema")
        columnas = st.columns(len(her))
        for col, (_, f) in zip(columnas, her.iterrows()):
            with col:
                with st.container(border=True):
                    st.markdown(f"**{f['etapa']}**")
                    st.caption(f["herramienta"])
                    st.markdown(f"{_icono_coherencia(f['coherencia'])} {f['coherencia']}")
                    st.markdown(f"<small>{f['funcion']}</small>", unsafe_allow_html=True)
        tabla = her.drop(columns=["orden"]).rename(columns={
            "etapa": "Etapa", "herramienta": "Herramienta", "funcion": "Función",
            "recibe_de": "Recibe de", "entrega_a": "Entrega a",
            "indicador": "Indicador: As-Is → To-Be (estándar)",
            "pasos_del_flujo": "Tareas del diagrama", "coherencia": "Coherencia",
            "observacion": "Observación",
        })
        tabla["Coherencia"] = [f"{_icono_coherencia(c)} {c}" for c in tabla["Coherencia"]]
        columnas_orden = ["Etapa"] + [c for c in tabla.columns if c != "Etapa"]
        st.dataframe(tabla[columnas_orden], hide_index=True)

    # --- 3. Documentos y formatos que circulan en el flujo ------------------
    pasos = fi["pasos"]
    if not pasos.empty:
        st.markdown("##### Documentos y datos que se intercambian en el flujo")
        etapas = ["1. CLASIFICAR", "2. ORDENAR", "3. REGISTRAR", "4. REPONER",
                  "5. CONTROLAR", "Sistema (general)"]
        filtro = st.multiselect("Filtrar por etapa", etapas, placeholder="Todas las etapas")
        vista = pasos
        if filtro:
            vista = pasos[pasos["etapa"].apply(lambda e: any(f in e for f in filtro))]
        st.dataframe(
            vista.rename(columns={
                "n": "N.°", "documento": "Documento / formato", "oe": "O.E",
                "etapa": "Etapa(s)", "integracion": "Integración: dato que entrega",
            }),
            hide_index=True,
        )


# ---------------------------------------------------------------------------
# 5. ESTRUCTURA GENERAL: titulo + menu lateral
# ---------------------------------------------------------------------------
PAGINAS = {
    "1. Planteamiento": pagina_planteamiento,
    "2. Flujo integrado": pagina_flujo_integrado,
    "3. Resumen": pagina_resumen,
    "4. As-Is vs To-Be vs Estándar": pagina_comparacion,
    "5. Semaforización": pagina_semaforo,
    "6. Flujo de caja": pagina_flujo,
}


def main() -> None:
    st.title("📊 Dashboard de resultados – Bodega Nancy y Belén")
    st.caption(
        "Propuesta de mejora de la gestión operativa · Gestión Estratégica de "
        "Operaciones · Lima, 2026"
    )

    try:
        datos = obtener_datos()
    except Exception as error:  # muestra el error en pantalla, sin romper la app
        st.error(f"No se pudieron cargar los datos del Excel:\n\n{error}")
        st.stop()

    with st.sidebar:
        st.header("Navegación")
        pagina = st.radio("Ir a:", list(PAGINAS.keys()))
        st.divider()
        if st.button("🔄 Recargar datos del Excel"):
            st.cache_data.clear()
            st.rerun()
        st.caption("Fuente: Esquema_Proyecto_Final.xlsx")

    PAGINAS[pagina](datos)

main()
