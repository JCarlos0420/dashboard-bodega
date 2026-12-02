"""
carga_datos.py
--------------
Paso 2 del dashboard de Bodega Nancy y Belen.

Lee del Excel del proyecto SOLO las hojas de resultados:
    - "Resultados-Indicadores"  -> As-Is, To-Be, Estandar e impacto economico
    - "SEMAFORIZACIÓN"          -> parametros del semaforo (meta y limite rojo)
    - "Flujo Caja"              -> supuestos, inversion, costos, flujo mensual,
                                   VAN, TIR, B/C y periodo de recuperacion

y los devuelve como tablas limpias de pandas (DataFrame) para usarlas en el
dashboard (app.py).

Como probarlo (desde la terminal de VS Code, con el .venv activado):
    python src/carga_datos.py
"""

import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import openpyxl
import pandas as pd

# ---------------------------------------------------------------------------
# 1. CONFIGURACION
#    Si mueves tablas dentro del Excel, solo cambia estos numeros.
# ---------------------------------------------------------------------------
CARPETA_PROYECTO = Path(__file__).resolve().parent.parent
RUTA_EXCEL = CARPETA_PROYECTO / "data" / "Esquema_Proyecto_Final.xlsx"

HOJA_RESULTADOS = "Resultados-Indicadores"
HOJA_SEMAFORO = "SEMAFORIZACIÓN"
HOJA_FLUJO = "Flujo Caja"

# IMPORTANTE: las tablas se BUSCAN por su texto (columna B o C), no por un
# numero de fila fijo. Asi el codigo sigue funcionando aunque agregues o
# quites filas en el Excel. Solo no cambies estos textos:
TXT_ERI = "ERI"                                   # Resultados-Indicadores, col. C
TXT_SUPUESTOS_INI = "Tasa de descuento anual (COK)"
TXT_SUPUESTOS_FIN = "Días de atención al año"
TXT_INVERSION_INI = "2. Inversión inicial"
TXT_INVERSION_TOTAL = "INVERSIÓN TOTAL"
TXT_COSTOS_INI = "3. Costos operativos"
TXT_COSTO_TOTAL = "COSTO OPERATIVO TOTAL ANUAL"
TXT_MESES = "Concepto / Mes"
TXT_RESUMEN_SEMAFORO = "Resumen del semáforo"

# ORDEN DE APLICACION DE LAS HERRAMIENTAS (etapas del sistema integrado).
# Para cambiar el orden, solo cambia el numero de "orden".
#   codigo: (objetivo, orden, etapa, herramienta)
ETAPAS = {
    "ERI":   ("Problema principal", 0, "PROBLEMA PRINCIPAL", "Exactitud del registro de inventarios"),
    "IND.4": ("O.E 4", 1, "CLASIFICAR", "Análisis ABC"),
    "IND.5": ("O.E 5", 2, "ORDENAR", "5S y control visual"),
    "IND.3": ("O.E 3", 3, "REGISTRAR", "Kardex en Excel"),
    "IND.1": ("O.E 1", 4, "REPONER", "ROP + stock de seguridad"),
    "IND.2": ("O.E 2", 5, "CONTROLAR", "Conteo cíclico + tablero"),
}

# Mismo orden, pero buscando por objetivo ("O.E 4" -> etapa 1 CLASIFICAR)
ETAPA_POR_OE = {v[0]: (v[1], v[2], v[3]) for k, v in ETAPAS.items() if k != "ERI"}


def etapa_de_texto(texto: str):
    """'O.E 1 – Revision de stock' -> (4, '4. REPONER'). Sin O.E -> (6, 'Sistema (general)').
    Si menciona varios O.E (p. ej. 'O.E 2 · O.E 4'), usa el primero."""
    m = re.match(r"\s*O\.?\s*E\.?\s*(\d)", str(texto))
    if m and f"O.E {m.group(1)}" in ETAPA_POR_OE:
        orden, etapa, _ = ETAPA_POR_OE[f"O.E {m.group(1)}"]
        return orden, f"{orden}. {etapa}"
    return 6, "Sistema (general)"


def etapas_de_texto(texto: str) -> str:
    """'O.E 1 · O.E 3' -> '3. REGISTRAR · 4. REPONER' (todas las etapas mencionadas)."""
    t = str(texto)
    if "O.E" not in t.replace("O. E", "O.E"):
        return "Sistema (general)"
    numeros = sorted({ETAPA_POR_OE[f"O.E {n}"][0] for n in re.findall(r"\d", t)
                      if f"O.E {n}" in ETAPA_POR_OE})
    nombres = {v[0]: v[1] for v in ETAPA_POR_OE.values()}
    return " · ".join(f"{o}. {nombres[o]}" for o in numeros) or "Sistema (general)"


# ---------------------------------------------------------------------------
# 2. FUNCIONES DE APOYO
# ---------------------------------------------------------------------------
def abrir_excel(ruta: Path = RUTA_EXCEL) -> openpyxl.Workbook:
    """Abre el Excel leyendo los VALORES calculados (no las formulas)."""
    if not ruta.exists():
        raise FileNotFoundError(
            f"No encuentro el Excel en: {ruta}\n"
            "Copia tu archivo a la carpeta 'data' con el nombre "
            "'Esquema_Proyecto_Final.xlsx'."
        )
    return openpyxl.load_workbook(ruta, data_only=True)


def valor(hoja, celda: str):
    """Lee una celda. Si una formula no tiene valor guardado, avisa."""
    v = hoja[celda].value
    if v is None:
        raise ValueError(
            f"La celda {hoja.title}!{celda} esta vacia. Si tiene una formula, "
            "abre el Excel en Microsoft Excel, guardalo y vuelve a intentar."
        )
    return v


def buscar_fila(hoja, texto: str, columna: str = "B", desde: int = 1) -> int:
    """Devuelve la primera fila (desde 'desde') cuya celda empieza con 'texto'."""
    for r in range(desde, hoja.max_row + 1):
        v = hoja[f"{columna}{r}"].value
        if isinstance(v, str) and v.strip().startswith(texto):
            return r
    raise ValueError(
        f"No encontre el texto '{texto}' en la columna {columna} de la hoja "
        f"'{hoja.title}'. Revisa que ese titulo siga escrito igual en el Excel."
    )


def _normalizar(texto: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(t.lower().split())


def buscar_hoja(wb, nombre: str):
    """Busca una hoja sin importar mayusculas, tildes ni espacios extra."""
    objetivo = _normalizar(nombre)
    for n in wb.sheetnames:
        if _normalizar(n) == objetivo:
            return n
    for n in wb.sheetnames:                      # coincidencia parcial
        if objetivo in _normalizar(n):
            return n
    return None


def codigo_de(nombre_indicador: str) -> str:
    """'IND.1 – % de quiebres...' -> 'IND.1'   |   'ERI – ...' -> 'ERI'"""
    return nombre_indicador.split("–")[0].split(" ")[0].strip()


# ---------------------------------------------------------------------------
# 3. RESULTADOS: AS-IS vs TO-BE vs ESTANDAR
# ---------------------------------------------------------------------------
def cargar_resultados(wb) -> pd.DataFrame:
    h = wb[HOJA_RESULTADOS]
    fila_eri = buscar_fila(h, TXT_ERI, columna="C")
    filas = []
    for r in range(fila_eri, fila_eri + 6):          # ERI + IND.1 ... IND.5
        nombre = valor(h, f"C{r}")
        cod = codigo_de(nombre)
        objetivo, orden, etapa, herramienta = ETAPAS.get(cod, ("", 9, "", ""))
        filas.append({
            "codigo": cod,
            "nombre_corto": valor(h, f"M{r}"),       # p. ej. 'IND.1 Quiebres'
            "objetivo": objetivo,
            "orden": orden,
            "etapa": etapa if cod == "ERI" else f"{orden}. {etapa}",
            "herramienta": herramienta,
            "indicador": nombre.split("–", 1)[-1].strip(),
            "sentido": valor(h, f"L{r}"),            # 'Mayor' o 'Menor' es mejor
            "as_is": float(valor(h, f"D{r}")),
            "to_be": float(valor(h, f"F{r}")),
            "estandar": float(valor(h, f"I{r}")),
            "impacto_antes": float(valor(h, f"E{r}")),
            "impacto_despues": float(valor(h, f"G{r}")),
            "variacion_texto": valor(h, f"H{r}"),
            "tipo_dato_as_is": valor(h, f"J{r}"),
            "tipo_dato_to_be": valor(h, f"K{r}"),
        })
    df = pd.DataFrame(filas).sort_values("orden").reset_index(drop=True)
    df["etiqueta"] = df.apply(
        lambda f: "ERI · Problema principal" if f["codigo"] == "ERI"
        else f"{f['etapa']} · {f['codigo']}",
        axis=1,
    )

    # Columnas calculadas utiles para los graficos
    df["mejora_pts"] = (df["to_be"] - df["as_is"]) * 100
    df["ahorro"] = df["impacto_antes"] - df["impacto_despues"]
    df["cumple_estandar"] = df.apply(
        lambda f: f["to_be"] >= f["estandar"] if f["sentido"] == "Mayor"
        else f["to_be"] <= f["estandar"],
        axis=1,
    )
    return df


def cargar_total_resultados(wb) -> dict:
    h = wb[HOJA_RESULTADOS]
    r = buscar_fila(h, TXT_ERI, columna="C") + 6     # fila "Total de la propuesta"
    antes = float(valor(h, f"E{r}"))
    despues = float(valor(h, f"G{r}"))
    return {
        "impacto_antes": antes,
        "impacto_despues": despues,
        "ahorro": antes - despues,
        "variacion_texto": valor(h, f"H{r}"),
    }


# ---------------------------------------------------------------------------
# 4. PARAMETROS DEL SEMAFORO
# ---------------------------------------------------------------------------
def cargar_parametros_semaforo(wb) -> pd.DataFrame:
    h = wb[HOJA_SEMAFORO]
    fila_eri = buscar_fila(h, "ERI")
    filas = []
    for r in range(fila_eri, fila_eri + 6):
        filas.append({
            "nombre_corto": valor(h, f"B{r}"),
            "sentido": valor(h, f"C{r}"),
            "linea_base": float(valor(h, f"D{r}")),
            "meta": float(valor(h, f"E{r}")),
            "limite_rojo": float(valor(h, f"F{r}")),
        })
    return pd.DataFrame(filas)


# ---------------------------------------------------------------------------
# 5. FLUJO DE CAJA
# ---------------------------------------------------------------------------
def _tabla_concepto_monto(h, filas, col_monto="C", col_fuente="E"):
    """Lee concepto / monto / fuente. Ignora las filas vacias."""
    datos = []
    for r in filas:
        concepto = h[f"B{r}"].value
        if concepto is None or str(concepto).strip() == "":
            continue                       # fila vacia: se salta
        datos.append({
            "concepto": str(concepto).strip(),
            "monto": h[f"{col_monto}{r}"].value,
            "fuente": h[f"{col_fuente}{r}"].value or "",
        })
    return pd.DataFrame(datos)


def _inicio_tabla(h, texto_seccion: str) -> int:
    """Primera fila de datos: la que sigue al encabezado 'Concepto' de la seccion."""
    sec = buscar_fila(h, texto_seccion)
    return buscar_fila(h, "Concepto", desde=sec) + 1


def cargar_flujo_caja(wb) -> dict:
    h = wb[HOJA_FLUJO]

    # Supuestos: desde "Tasa de descuento anual" hasta "Dias de atencion"
    r1 = buscar_fila(h, TXT_SUPUESTOS_INI)
    r2 = buscar_fila(h, TXT_SUPUESTOS_FIN, desde=r1)   # tabla de la seccion 1
    supuestos = _tabla_concepto_monto(h, range(r1, r2 + 1))

    # Inversion: filas entre el encabezado de la seccion 2 y "INVERSION TOTAL"
    ini = _inicio_tabla(h, TXT_INVERSION_INI)
    fila_inv_total = buscar_fila(h, TXT_INVERSION_TOTAL, desde=ini)
    inversion = _tabla_concepto_monto(h, range(ini, fila_inv_total))

    # Costos operativos: entre la seccion 3 y "COSTO OPERATIVO TOTAL ANUAL"
    ini = _inicio_tabla(h, TXT_COSTOS_INI)
    fila_costo_total = buscar_fila(h, TXT_COSTO_TOTAL, desde=ini)
    costos = _tabla_concepto_monto(h, range(ini, fila_costo_total))

    # Los montos de inversion y costos deben ser numeros (texto o vacio -> 0)
    for tabla in (inversion, costos):
        tabla["monto"] = pd.to_numeric(tabla["monto"], errors="coerce").fillna(0.0)
        etapas = tabla["concepto"].map(etapa_de_texto)
        tabla["orden"] = [e[0] for e in etapas]
        tabla["etapa"] = [e[1] for e in etapas]
    inversion = inversion.sort_values("orden", kind="stable").reset_index(drop=True)
    costos = costos.sort_values("orden", kind="stable").reset_index(drop=True)

    # Flujo mensual: fila "Concepto / Mes" y las 7 filas siguientes
    fila_meses = buscar_fila(h, TXT_MESES)
    columnas = [openpyxl.utils.get_column_letter(c) for c in range(3, 16)]  # C..O
    meses = [int(valor(h, f"{c}{fila_meses}")) for c in columnas]
    nombres = [
        "ahorro",
        "costos_operativos",
        "inversion",
        "flujo_neto",
        "flujo_acumulado",
        "flujo_descontado",
        "descontado_acumulado",
    ]
    flujo = pd.DataFrame({"mes": meses})
    for i, nombre in enumerate(nombres, start=1):
        flujo[nombre] = [float(valor(h, f"{c}{fila_meses + i}")) for c in columnas]

    # Indicadores economicos: se buscan por su nombre en la columna B
    def ind(texto):
        return valor(h, f"C{buscar_fila(h, texto)}")

    indicadores = {
        "van": float(ind("VAN (valor actual neto)")),
        "tir_mensual": float(ind("TIR mensual")),
        "bc": float(ind("Relación beneficio / costo (B/C)")),
        "recuperacion_mes": int(ind("Periodo de recuperación (mes)")),
        "beneficio_neto_anio1": float(ind("Beneficio neto del año 1")),
        "decision_excel": ind("DECISIÓN"),
        "cok_anual": float(ind(TXT_SUPUESTOS_INI)),
        "cok_mensual": float(ind("Tasa de descuento mensual")),
        "inversion_total": float(valor(h, f"C{fila_inv_total}")),
        "costo_operativo_anual": float(valor(h, f"C{fila_costo_total}")),
    }

    # Texto de decision generado aqui (el del Excel depende del idioma de Excel)
    i = indicadores
    viable = i["van"] > 0 and i["bc"] > 1 and i["tir_mensual"] > i["cok_mensual"]
    i["viable"] = viable
    i["decision"] = (
        f"{'VIABLE' if viable else 'NO VIABLE'}: VAN = S/ {i['van']:,.2f} "
        f"{'>' if i['van'] > 0 else '<='} 0, B/C = {i['bc']:.2f} "
        f"{'>' if i['bc'] > 1 else '<='} 1 y TIR mensual = {i['tir_mensual']:.2%} "
        f"{'>' if i['tir_mensual'] > i['cok_mensual'] else '<='} "
        f"COK mensual = {i['cok_mensual']:.2%}."
    )

    return {
        "supuestos": supuestos,
        "inversion": inversion,
        "costos": costos,
        "flujo": flujo,
        "indicadores": indicadores,
    }


# ---------------------------------------------------------------------------
# 5b. HOJA PLANTEAMIENTO (matriz del trabajo)
# ---------------------------------------------------------------------------
HOJA_PLANTEAMIENTO = "PLANTEAMIENTO"


def _texto(hoja, celda: str, quitar_titulo: bool = False):
    """Lee una celda de texto sin fallar si esta vacia.
    quitar_titulo=True quita la primera linea tipo 'As-Is' o 'Conclusion...'."""
    v = hoja[celda].value
    if v is None:
        return ""
    t = str(v).strip()
    if quitar_titulo and "\n\n" in t:
        t = t.split("\n\n", 1)[1].strip()
    return t


def cargar_planteamiento(wb) -> dict:
    """
    Devuelve:
      'general'   -> dict con problema, objetivo general, ERI, etc.
      'objetivos' -> DataFrame con una fila por objetivo especifico, ya
                     ordenado por etapa (CLASIFICAR ... CONTROLAR).
    """
    nombre = buscar_hoja(wb, HOJA_PLANTEAMIENTO)
    if nombre is None:
        return None
    h = wb[nombre]

    def numero_junto_a(texto, col_texto="D", col_valor="E"):
        try:
            r = buscar_fila(h, texto, columna=col_texto)
            v = h[f"{col_valor}{r}"].value
            return float(v) if isinstance(v, (int, float)) else None
        except ValueError:
            return None

    general = {
        "problema_titulo": _texto(h, "B2"),
        "problema": _texto(h, "B9"),
        "variable": _texto(h, "L2"),
        "sistema": _texto(h, "L3"),
        "objetivo_general": _texto(h, "P3"),
        "eri_as_is": _texto(h, "T3", True),
        "eri_to_be": _texto(h, "U3", True),
        "eri_estandar": _texto(h, "V3", True),
        "ee_as_is": _texto(h, "Y3", True),
        "ee_to_be": _texto(h, "Z3", True),
        "conclusion_general": _texto(h, "AD2", True),
        "recomendacion_general": _texto(h, "AF2", True),
        "indicador_principal": _texto(h, "D8"),
        "eri_valor": numero_junto_a("% Exactitud") or numero_junto_a(" % Exactitud"),
        "brecha": numero_junto_a("Brecha", col_texto="D"),
        "valor_referencia": numero_junto_a("Valor referencia"),
        "fuente_referencia": _texto(h, "D12"),
        "impacto_economico": numero_junto_a("Impacto económico"),
        "impacto_pct_facturacion": numero_junto_a("Valor %"),
        "facturacion_anual": h["D19"].value if isinstance(h["D19"].value, (int, float)) else None,
        "referencia_bibliografica": _texto(h, "C29"),
    }
    # ERI y brecha estan en la fila siguiente a su etiqueta / en la misma fila
    if general["eri_valor"] is None and isinstance(h["E8"].value, (int, float)):
        general["eri_valor"] = float(h["E8"].value)
    if general["brecha"] is None and isinstance(h["E6"].value, (int, float)):
        general["brecha"] = float(h["E6"].value)

    # Bloques de los 5 objetivos: la fila con 'Objetivo n' en la columna P es el
    # encabezado; los datos estan en la fila siguiente.
    objetivos = []
    for n in range(1, 6):
        try:
            r = buscar_fila(h, f"Objetivo {n}", columna="P") + 1
        except ValueError:
            continue
        orden, etapa, herramienta_corta = ETAPA_POR_OE.get(f"O.E {n}", (9, "", ""))
        objetivos.append({
            "orden": orden,
            "etapa": f"{orden}. {etapa}",
            "herramienta_corta": herramienta_corta,
            "objetivo": f"O.E {n}",
            "motivo": _texto(h, f"H{r}"),
            "causa_raiz": _texto(h, f"J{r}"),
            "indicador": _texto(h, f"L{r}"),
            "herramienta": _texto(h, f"N{r}"),
            "objetivo_especifico": _texto(h, f"P{r}"),
            "articulo": _texto(h, f"R{r}"),
            "as_is": _texto(h, f"T{r}"),
            "to_be": _texto(h, f"U{r}"),
            "estandar": _texto(h, f"V{r}"),
            "ee_as_is": _texto(h, f"Y{r}"),
            "ee_to_be": _texto(h, f"Z{r}"),
            "otros_impactos": _texto(h, f"AB{r}"),
            "conclusion": _texto(h, f"AD{r}"),
            "recomendacion": _texto(h, f"AF{r}"),
        })
    df = pd.DataFrame(objetivos)
    if not df.empty:
        df = df.sort_values("orden").reset_index(drop=True)
    return {"general": general, "objetivos": df}


# ---------------------------------------------------------------------------
# 5c. HOJA FLUJO INTEGRADO (diagrama + tablas)
# ---------------------------------------------------------------------------
HOJA_FLUJO_INTEGRADO = "Flujo integrado"

_NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def _rels(z: zipfile.ZipFile, ruta_xml: str) -> dict:
    """Lee el archivo .rels de una parte del Excel: {Id: ruta_destino}."""
    carpeta, nombre = posixpath.split(ruta_xml)
    ruta_rels = posixpath.join(carpeta, "_rels", nombre + ".rels")
    if ruta_rels not in z.namelist():
        return {}
    raiz = ET.fromstring(z.read(ruta_rels))
    salida = {}
    for rel in raiz.findall("rel:Relationship", _NS):
        destino = rel.get("Target")
        if destino.startswith("/"):
            destino = destino.lstrip("/")
        else:
            destino = posixpath.normpath(posixpath.join(carpeta, destino))
        salida[rel.get("Id")] = destino
    return salida


def extraer_imagen_hoja(ruta: Path, nombre_hoja: str):
    """
    Saca del Excel la imagen (la mas grande) pegada en una hoja.
    Devuelve (bytes, extension) o (None, None) si la hoja no tiene imagen.
    """
    try:
        with zipfile.ZipFile(ruta) as z:
            libro = ET.fromstring(z.read("xl/workbook.xml"))
            rid = None
            for hoja in libro.find("m:sheets", _NS):
                if hoja.get("name") == nombre_hoja:
                    rid = hoja.get(f"{{{_NS['r']}}}id")
            if rid is None:
                return None, None
            ruta_hoja = _rels(z, "xl/workbook.xml")[rid]
            imagenes = []
            for destino in _rels(z, ruta_hoja).values():
                if "/drawings/" in destino and destino.endswith(".xml"):
                    for img in _rels(z, destino).values():
                        if "/media/" in img:
                            imagenes.append(img)
            if not imagenes:
                return None, None
            mayor = max(imagenes, key=lambda n: z.getinfo(n).file_size)
            return z.read(mayor), mayor.rsplit(".", 1)[-1].lower()
    except (KeyError, zipfile.BadZipFile, ET.ParseError):
        return None, None


def _tabla_desde_encabezado(h, texto_encabezado: str, columna: str, columnas: list):
    """Lee una tabla: busca su encabezado y lee filas hasta la primera vacia."""
    try:
        r = buscar_fila(h, texto_encabezado, columna=columna) + 1
    except ValueError:
        return pd.DataFrame(columns=[c[1] for c in columnas])
    filas = []
    while r <= h.max_row and h[f"B{r}"].value not in (None, ""):
        filas.append({nombre: _texto(h, f"{col}{r}") for col, nombre in columnas})
        r += 1
    return pd.DataFrame(filas)


def cargar_flujo_integrado(wb, ruta: Path) -> dict:
    nombre = buscar_hoja(wb, HOJA_FLUJO_INTEGRADO)
    if nombre is None:
        return None
    h = wb[nombre]

    # Tabla 1: documentos / formatos del flujo (pasos numerados)
    pasos = _tabla_desde_encabezado(h, "DOCUMENTO / FORMATO", "B", [
        ("B", "documento"), ("C", "oe"), ("D", "integracion"),
    ])
    if not pasos.empty:
        pasos.insert(0, "n", range(1, len(pasos) + 1))
        pasos["etapa"] = pasos["oe"].map(etapas_de_texto)

    # Tabla 2: funcion y coherencia de cada herramienta en el sistema
    herramientas = _tabla_desde_encabezado(h, "Función en el sistema", "C", [
        ("B", "herramienta"), ("C", "funcion"), ("D", "recibe_de"),
        ("E", "entrega_a"), ("F", "indicador"), ("H", "pasos_del_flujo"),
        ("I", "coherencia"), ("J", "observacion"),
    ])
    if not herramientas.empty:
        etapas = herramientas["herramienta"].map(etapa_de_texto)
        herramientas["orden"] = [e[0] for e in etapas]
        herramientas["etapa"] = [e[1] for e in etapas]
        herramientas = herramientas.sort_values("orden").reset_index(drop=True)

    imagen, extension = extraer_imagen_hoja(ruta, nombre)
    return {"pasos": pasos, "herramientas": herramientas,
            "imagen": imagen, "extension": extension}


def cargar_resumen_semaforo_excel(wb) -> dict:
    """Lee el 'Resumen del semaforo' de la hoja (Verde/Amarillo/Rojo)."""
    h = wb[HOJA_SEMAFORO]
    r = buscar_fila(h, TXT_RESUMEN_SEMAFORO)
    resumen = {}
    for fila in range(r + 1, r + 6):
        color = h[f"B{fila}"].value
        if color in ("Verde", "Amarillo", "Rojo"):
            resumen[color] = (int(h[f"D{fila}"].value or 0), int(h[f"E{fila}"].value or 0))
    return resumen


# ---------------------------------------------------------------------------
# 6. FUNCION PRINCIPAL: carga todo de una sola vez
# ---------------------------------------------------------------------------
def cargar_todo(ruta: Path = RUTA_EXCEL) -> dict:
    wb = abrir_excel(ruta)
    resultados = cargar_resultados(wb)
    semaforo = cargar_parametros_semaforo(wb)

    # Une los limites del semaforo a cada indicador (por su nombre corto)
    resultados = resultados.merge(
        semaforo[["nombre_corto", "meta", "limite_rojo"]],
        on="nombre_corto",
        how="left",
    )
    return {
        "resultados": resultados,
        "total": cargar_total_resultados(wb),
        "semaforo_parametros": semaforo,
        "semaforo_resumen_excel": cargar_resumen_semaforo_excel(wb),
        "flujo_caja": cargar_flujo_caja(wb),
        "planteamiento": cargar_planteamiento(wb),
        "flujo_integrado": cargar_flujo_integrado(wb, ruta),
        "hojas_excel": list(wb.sheetnames),
    }


# ---------------------------------------------------------------------------
# 7. PRUEBA RAPIDA: python src/carga_datos.py
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    pd.set_option("display.width", 160)
    pd.set_option("display.max_columns", 20)

    datos = cargar_todo()

    print("\n=== RESULTADOS (As-Is / To-Be / Estandar) ===")
    print(datos["resultados"][
        ["codigo", "objetivo", "sentido", "as_is", "to_be",
         "estandar", "limite_rojo", "cumple_estandar", "ahorro"]
    ].round(3).to_string(index=False))

    t = datos["total"]
    print(f"\nImpacto total: S/ {t['impacto_antes']:,.2f} -> "
          f"S/ {t['impacto_despues']:,.2f}  (ahorro S/ {t['ahorro']:,.2f})")

    fc = datos["flujo_caja"]
    print("\n=== FLUJO DE CAJA (S/) ===")
    print(fc["flujo"][["mes", "ahorro", "costos_operativos", "inversion",
                       "flujo_neto", "descontado_acumulado"]]
          .round(2).to_string(index=False))

    i = fc["indicadores"]
    print("\n=== INDICADORES ECONOMICOS ===")
    print(f"VAN: S/ {i['van']:,.2f} | TIR mensual: {i['tir_mensual']:.1%} | "
          f"B/C: {i['bc']:.2f} | Recuperacion: mes {i['recuperacion_mes']}")
    print(f"Inversion: S/ {i['inversion_total']:,.2f} | "
          f"Costo operativo anual: S/ {i['costo_operativo_anual']:,.2f}")
    print(f"Decision: {i['decision']}")
    print("\nOK: datos cargados correctamente.")
