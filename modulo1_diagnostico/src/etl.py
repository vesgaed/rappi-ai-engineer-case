"""ETL de los datos operacionales de Rappi Monterrey (estilo funcional).

Entrada : modulo1_diagnostico/data/raw/       -> los 3 CSV originales del caso, sin modificar.
Salida  : modulo1_diagnostico/data/processed/ -> 3 tablas limpias y enriquecidas.

Flujo (cada paso es una función pura: recibe un DataFrame y devuelve uno nuevo, sin modificar la entrada)

  EXTRAER     leer_fuentes()           todo se lee como texto: el ETL decide cada tipo
  NORMALIZAR  normalizar_<tabla>()     nombres snake_case, espacios, coma decimal -> punto, tipos, fechas
  VALIDAR     auditar() / exigir()     controles de calidad; aborta si falla uno crítico
  TRANSFORMAR construir_catalogo()     zonas + polígonos reparados + área + vecinas + supuestos de contexto
              construir_operaciones()  calendario + contexto de zona + métricas operativas por fila
  CARGAR      guardar()                escribe los CSV procesados

Uso: python modulo1_diagnostico/src/etl.py   (desde la raíz del repositorio)

Problemas de origen que resuelve (verificados en los CSV):
  - Coma decimal en EARNINGS, PRECIPITATION_MM, LATITUDE_CENTER, LONGITUDE_CENTER ("54,4").
  - Nombres de columna en mayúsculas e inconsistentes (ZONE vs ZONE_NAME).
  - 2 polígonos WKT truncados a 32,767 caracteres (límite de celda de Excel): Santiago y Carretera Nacional.
  - Todo llega como texto: horas, conteos, fechas.
"""

from datetime import datetime, timezone
from functools import reduce
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely import affinity, wkt
from shapely.errors import GEOSException
from shapely.geometry import Polygon

from zonas import asignar_zona

# ------------------------------------------------------------------ Configuración
RAIZ = Path(__file__).resolve().parents[1]
REPO_ROOT = RAIZ.parent
ORIGEN = RAIZ / "data" / "raw"
DESTINO = RAIZ / "data" / "processed"
RUTA_LOG_ETL = REPO_ROOT / "logs" / "etl_auditoria.jsonl"

logger = logging.getLogger("rappi.modulo1.etl")


class ErrorDatosETL(ValueError):
    """Error de integridad o ausencia de datos en el pipeline ETL (hereda de ValueError)."""


COLUMNAS_REQUERIDAS = {
    "operaciones": {"COUNTRY", "DATE", "HOUR", "CITY", "ZONE", "CONNECTED_RT", "ORDERS", "EARNINGS", "PRECIPITATION_MM"},
    "zonas": {"ZONE", "LATITUDE_CENTER", "LONGITUDE_CENTER", "DESCRIPTION"},
    "poligonos": {"ZONE_ID", "ZONE_NAME", "GEOMETRY_WKT"},
}

FUENTES = {
    "operaciones": "rappi_delivery_case_data.xlsx - RAW_DATA.csv",
    "zonas": "rappi_delivery_case_data.xlsx - ZONE_INFO.csv",
    "poligonos": "rappi_delivery_case_data.xlsx - ZONE_POLYGONS.csv",
}

LIMITE_CELDA_EXCEL = 32_767
KM_POR_GRADO_LON = 100.34          # a la latitud de Monterrey (~25.7° N)
KM_POR_GRADO_LAT = 110.78
DISTANCIA_VECINAS_KM = 0.3         # tolerancia para considerar dos zonas adyacentes

DIAS_SEMANA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")

# Supuestos del analista derivados de DESCRIPTION (no son datos del caso). Elevación relativa al valle.
PERFIL_URBANO = {
    "Centro": "Comercial y oficinas",
    "San Pedro": "Corporativo y residencial alto ticket",
    "Independencia": "Barrio popular de alta densidad",
    "Apodaca Centro": "Industrial y logístico",
    "MTY_Apodaca_Huinalá": "Industrial y logístico",
    "Carretera Nacional": "Corredor carretero comercial",
    "Santiago": "Rural / montaña",
}
ELEVACION_RELATIVA_M = {"Santiago": 500, "Santa Catarina": 150, "San Pedro": 100, "Cumbres Poniente": 80}
ACCESO_VIAL = {"Santiago": "Acceso único por carretera", "Carretera Nacional": "Corredor carretero"}

# Regímenes del ratio: (condición, etiqueta). Umbrales del caso + 2 bandas intermedias propias.
REGIMENES = (
    (lambda r: r < 0.5, "<0.5 Sobre-oferta"),
    (lambda r: r < 0.9, "0.5-0.9 Holgura"),
    (lambda r: r <= 1.2, "0.9-1.2 Saludable"),
    (lambda r: r <= 1.8, "1.2-1.8 Alerta"),
    (lambda r: r > 1.8, ">1.8 Saturación"),
)


# ------------------------------------------------------------------ 1. Extraer
def leer_fuentes(origen=ORIGEN):
    """Lee los 3 CSV originales como texto (sin interpretar tipos ni decimales)."""
    origen = Path(origen)
    tablas = {}
    for nombre, archivo in FUENTES.items():
        ruta = origen / archivo
        if not ruta.exists():
            raise ErrorDatosETL(f"Falta el archivo fuente requerido: {ruta}")
        df = pd.read_csv(ruta, dtype=str, keep_default_na=False)
        if df.empty:
            raise ErrorDatosETL(f"El archivo fuente está vacío: {ruta}")
        faltantes = COLUMNAS_REQUERIDAS[nombre] - set(df.columns)
        if faltantes:
            raise ErrorDatosETL(f"Faltan columnas esperadas en {ruta.name}: {sorted(faltantes)}")
        tablas[nombre] = df
    return tablas


# ------------------------------------------------------------------ 2. Normalizar (funciones genéricas)
def snake_case(df):
    """COLUMN_NAME -> column_name."""
    return df.rename(columns=lambda c: c.strip().lower().replace(" ", "_"))


def recortar_texto(df):
    """Quita espacios al inicio/fin de todas las celdas de texto."""
    return df.apply(lambda col: col.str.strip())


def a_decimal(*columnas):
    """Devuelve una función que convierte columnas con coma decimal ("54,4") a float."""
    def convertir(df):
        return df.assign(**{
            c: pd.to_numeric(df[c].str.replace(",", ".", regex=False), errors="raise") for c in columnas
        })
    return convertir


def a_entero(*columnas):
    """Devuelve una función que convierte columnas de texto a enteros."""
    def convertir(df):
        return df.assign(**{c: pd.to_numeric(df[c], errors="raise").astype(int) for c in columnas})
    return convertir


def renombrar(mapa):
    """Devuelve una función que renombra columnas."""
    return lambda df: df.rename(columns=mapa)


def componer(*pasos):
    """Encadena funciones DataFrame -> DataFrame de izquierda a derecha."""
    return lambda df: reduce(lambda acumulado, paso: paso(acumulado), pasos, df)


# ------------------------------------------------------------------ 2. Normalizar (por tabla)
normalizar_operaciones = componer(
    snake_case,
    recortar_texto,
    a_entero("hour", "connected_rt", "orders"),
    a_decimal("earnings", "precipitation_mm"),
    lambda df: df.assign(date=pd.to_datetime(df["date"], format="%Y-%m-%d")),
)

normalizar_zonas = componer(
    snake_case,
    recortar_texto,
    a_decimal("latitude_center", "longitude_center"),
)

normalizar_poligonos = componer(
    snake_case,
    recortar_texto,
    renombrar({"zone_name": "zone"}),   # unifica el nombre de la clave con las otras tablas
    a_entero("zone_id"),
)


def normalizar(fuentes):
    """Aplica la normalización de cada tabla."""
    return {
        "operaciones": normalizar_operaciones(fuentes["operaciones"]),
        "zonas": normalizar_zonas(fuentes["zonas"]),
        "poligonos": normalizar_poligonos(fuentes["poligonos"]),
    }


# ------------------------------------------------------------------ 3. Validar
CONTROLES_CRITICOS = (
    "Registros duplicados (fecha, hora, zona)",
    "Celdas vacías",
    "Valores negativos",
    "Horas con 0 repartidores conectados",
    "Horas fuera de 0-23",
    "Zonas de operaciones sin catálogo",
    "Zonas sin polígono o polígonos sin zona",
)


def auditar(tablas):
    """Tabla de controles de calidad sobre los datos normalizados."""
    ops, zonas, poligonos = tablas["operaciones"], tablas["zonas"], tablas["poligonos"]
    numericas = ["connected_rt", "orders", "earnings", "precipitation_mm"]
    filas_esperadas = ops["date"].nunique() * 24 * ops["zone"].nunique()
    controles = {
        "Filas totales": len(ops),
        "Filas esperadas (días x 24 h x zonas)": filas_esperadas,
        "Registros duplicados (fecha, hora, zona)": ops.duplicated(["date", "hour", "zone"]).sum(),
        "Celdas vacías": sum(int((t.astype(str) == "").sum().sum()) for t in tablas.values()),
        "Valores negativos": (ops[numericas] < 0).sum().sum(),
        "Horas con 0 repartidores conectados": (ops["connected_rt"] == 0).sum(),
        "Horas fuera de 0-23": (~ops["hour"].between(0, 23)).sum(),
        "Zonas de operaciones sin catálogo": len(set(ops["zone"]) - set(zonas["zone"])),
        "Zonas sin polígono o polígonos sin zona": len(set(zonas["zone"]) ^ set(poligonos["zone"])),
        "Polígonos truncados (límite de celda Excel)": (poligonos["geometry_wkt"].str.len() >= LIMITE_CELDA_EXCEL).sum(),
    }
    return pd.DataFrame({"control": list(controles), "resultado": [int(v) for v in controles.values()]})


def exigir(auditoria):
    """Lanza un error si un control crítico no da 0 o si faltan filas. Devuelve la auditoría si todo está bien."""
    resultado = auditoria.set_index("control")["resultado"]
    fallidos = [c for c in CONTROLES_CRITICOS if resultado[c] != 0]
    if resultado["Filas totales"] != resultado["Filas esperadas (días x 24 h x zonas)"]:
        fallidos.append("Filas totales != filas esperadas")
    if fallidos:
        raise ErrorDatosETL(f"Los datos no pasan la validación: {fallidos}")
    return auditoria


# ------------------------------------------------------------------ 4. Transformar: zonas
def leer_poligono(texto):
    """WKT -> geometría válida.

    Si el WKT está truncado se descarta el último punto incompleto y se cierra el anillo. Esa línea
    de cierre puede cruzar el contorno, por eso se repara con make_valid (conserva toda el área).
    El resultado es APROXIMADO: zonas.asignar_zona tiene respaldo por cercanía para estos casos.
    """
    try:
        geometria = wkt.loads(texto)
    except GEOSException:
        cuerpo = texto.removeprefix("POLYGON ((").split(")")[0]
        geometria = Polygon([tuple(map(float, par.split())) for par in cuerpo.split(",")[:-1]])
    return geometria if geometria.is_valid else shapely.make_valid(geometria)


def a_kilometros(geometria):
    """Escala (lon, lat) en grados a km aproximados, para medir áreas y distancias."""
    return affinity.scale(geometria, xfact=KM_POR_GRADO_LON, yfact=KM_POR_GRADO_LAT, origin=(0, 0))


def zonas_vecinas(geometrias_km):
    """Serie: para cada zona, las zonas a menos de DISTANCIA_VECINAS_KM, separadas por ' | '."""
    return pd.Series({
        zona: " | ".join(sorted(
            otra for otra, h in geometrias_km.items() if otra != zona and g.distance(h) <= DISTANCIA_VECINAS_KM
        ))
        for zona, g in geometrias_km.items()
    })


def clasificar_relieve(elevacion_m):
    if elevacion_m >= 300:
        return "Montaña (~500 m)"
    return "Lomerío (80-150 m)" if elevacion_m > 0 else "Valle urbano"


COLUMNAS_CATALOGO = [
    "zone_id", "zone", "latitude_center", "longitude_center", "area_km2", "size_bucket",
    "urban_profile", "terrain_profile", "elevation_rel_m", "road_access_type", "neighbor_zones", "description",
]


def construir_catalogo(zonas, poligonos):
    """Devuelve (catalogo, poligonos_limpios) con geometría reparada y contexto por zona."""
    geometrias = poligonos.set_index("zone")["geometry_wkt"].map(leer_poligono)
    geometrias_km = geometrias.map(a_kilometros)

    catalogo = (
        poligonos[["zone_id", "zone"]]
        .merge(zonas, on="zone", validate="one_to_one")
        .assign(
            area_km2=lambda d: d["zone"].map(geometrias_km.map(lambda g: round(g.area, 2))),
            size_bucket=lambda d: pd.cut(d["area_km2"], bins=[0, 15, 40, np.inf],
                                         labels=["Compacta (<15 km²)", "Mediana (15-40 km²)", "Extensa (>40 km²)"]),
            urban_profile=lambda d: d["zone"].map(PERFIL_URBANO).fillna("Residencial / mixto"),
            elevation_rel_m=lambda d: d["zone"].map(ELEVACION_RELATIVA_M).fillna(0).astype(int),
            terrain_profile=lambda d: d["elevation_rel_m"].map(clasificar_relieve),
            road_access_type=lambda d: d["zone"].map(ACCESO_VIAL).fillna("Red vial urbana"),
            neighbor_zones=lambda d: d["zone"].map(zonas_vecinas(geometrias_km)),
        )
        .loc[:, COLUMNAS_CATALOGO]
        .sort_values("zone_id", ignore_index=True)
    )
    poligonos_limpios = (
        catalogo[["zone_id", "zone"]]
        .assign(geometry_wkt=lambda d: d["zone"].map(geometrias.map(lambda g: g.wkt)))
    )
    return catalogo, poligonos_limpios


def validar_centroides(catalogo, poligonos):
    """Cada centroide de ZONE_INFO debe asignarse a su propia zona (el Módulo 2 consulta el clima ahí)."""
    geometrias = [(f.zone_id, f.zone, wkt.loads(f.geometry_wkt)) for f in poligonos.itertuples()]
    resultado = catalogo[["zone", "latitude_center", "longitude_center"]].assign(
        asignacion=lambda d: [asignar_zona(lat, lon, geometrias)
                              for lat, lon in zip(d["latitude_center"], d["longitude_center"])],
        zona_asignada=lambda d: d["asignacion"].str[0],
        metodo=lambda d: d["asignacion"].str[1],
        correcto=lambda d: d["zona_asignada"] == d["zone"],
    ).drop(columns=["asignacion", "latitude_center", "longitude_center"])
    if not resultado["correcto"].all():
        raise ErrorDatosETL(f"Centroides mal asignados:\n{resultado[~resultado['correcto']]}")
    return resultado


# ------------------------------------------------------------------ 4. Transformar: operaciones
def clasificar_ratio(ratio):
    """Serie de ratios -> serie de regímenes operacionales."""
    condiciones, etiquetas = zip(*REGIMENES)
    return pd.Series(np.select([c(ratio) for c in condiciones], etiquetas, default="Sin clasificar"), index=ratio.index)


def agregar_calendario(df):
    return df.assign(
        day_of_month=df["date"].dt.day,
        day_name_es=df["date"].dt.day_of_week.map(dict(enumerate(DIAS_SEMANA))),
        day_type=np.where(df["date"].dt.day_of_week >= 5, "Fin de semana", "Semana laboral"),
        week_of_month=pd.cut(df["date"].dt.day, bins=[0, 3, 10, 17, 24, 31],
                             labels=["S1 (1-3)", "S2 (4-10)", "S3 (11-17)", "S4 (18-24)", "S5 (25-31)"]),
        quincena=pd.cut(df["date"].dt.day, bins=[0, 15, 31], labels=["Q1 (1-15)", "Q2 (16-31)"]),
        time_slot=pd.cut(df["hour"], bins=[-1, 5, 11, 17, 23],
                         labels=["00-05 Madrugada", "06-11 Mañana", "12-17 Tarde", "18-23 Noche"]),
    )


def agregar_contexto(catalogo):
    columnas = ["zone", "zone_id", "urban_profile", "terrain_profile", "road_access_type", "area_km2"]
    return lambda df: df.merge(catalogo[columnas], on="zone", validate="many_to_one")


def agregar_metricas_operativas(df):
    ratio = (df["orders"] / df["connected_rt"]).round(4)
    return df.assign(
        ratio=ratio,
        operational_regime=clasificar_ratio(ratio),
        is_saturated=ratio > 1.8,
        is_oversupply=ratio < 0.5,
        is_raining=df["precipitation_mm"] > 0,
        orders_per_km2=(df["orders"] / df["area_km2"]).round(4),
        total_earnings_mxn=(df["orders"] * df["earnings"]).round(2),
    )


COLUMNAS_OPERACIONES = [
    "country", "city", "date", "hour", "zone_id", "zone",
    "connected_rt", "orders", "earnings", "precipitation_mm",
    "ratio", "operational_regime", "is_saturated", "is_oversupply", "is_raining",
    "orders_per_km2", "total_earnings_mxn",
    "day_of_month", "day_name_es", "day_type", "week_of_month", "quincena", "time_slot",
    "urban_profile", "terrain_profile", "road_access_type", "area_km2",
]


def construir_operaciones(operaciones, catalogo):
    """Tabla horaria con calendario, contexto de zona y métricas por fila."""
    return componer(
        agregar_calendario,
        agregar_contexto(catalogo),
        agregar_metricas_operativas,
        lambda df: df[COLUMNAS_OPERACIONES].sort_values(["date", "hour", "zone_id"], ignore_index=True),
        lambda df: df.assign(date=df["date"].dt.strftime("%Y-%m-%d")),
    )(operaciones)


# ------------------------------------------------------------------ 5. Cargar
def guardar(tablas, destino=DESTINO):
    """Escribe cada tabla como CSV UTF-8 y devuelve un resumen."""
    destino.mkdir(parents=True, exist_ok=True)
    for nombre, tabla in tablas.items():
        tabla.to_csv(destino / nombre, index=False, encoding="utf-8")
    return pd.DataFrame(
        [(nombre, *tabla.shape, int(tabla.isna().sum().sum())) for nombre, tabla in tablas.items()],
        columns=["archivo", "filas", "columnas", "nulos"],
    )


def registrar_auditoria_etl(auditoria, resumen, ruta_log=RUTA_LOG_ETL):
    """Registra una línea JSONL auditable de la corrida ETL (efecto secundario aislado)."""
    ruta_log = Path(ruta_log)
    ruta_log.parent.mkdir(parents=True, exist_ok=True)
    registro = {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "auditoria": dict(zip(auditoria["control"], auditoria["resultado"])),
        "salidas": resumen.to_dict(orient="records"),
    }
    with ruta_log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(registro, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ Pipeline
def run_etl(origen=ORIGEN, destino=DESTINO, ruta_log=RUTA_LOG_ETL):
    """Ejecuta el ETL completo. Devuelve (operaciones, catalogo, poligonos, resumen)."""
    logger.info("Iniciando ETL desde %s", origen)
    tablas = normalizar(leer_fuentes(origen))
    auditoria = exigir(auditar(tablas))
    catalogo, poligonos = construir_catalogo(tablas["zonas"], tablas["poligonos"])
    validar_centroides(catalogo, poligonos)
    operaciones = construir_operaciones(tablas["operaciones"], catalogo)
    resumen = guardar({
        "operations_hourly_enriched.csv": operaciones,
        "zones_catalog_enriched.csv": catalogo,
        "zone_polygons_clean.csv": poligonos,
    }, destino)
    registrar_auditoria_etl(auditoria, resumen, ruta_log=ruta_log)
    logger.info("ETL completado exitosamente en %s", destino)
    return operaciones, catalogo, poligonos, resumen


if __name__ == "__main__":
    *_, resumen = run_etl()
    print(resumen.to_string(index=False))
