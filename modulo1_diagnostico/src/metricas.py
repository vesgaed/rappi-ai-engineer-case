"""Definiciones operacionales compartidas por el Módulo 1 (diagnóstico) y el Módulo 2 (motor).

Todas las cifras del análisis deben calcularse con estas funciones para que sean
consistentes y defendibles. Ver el glosario en modulo1_diagnostico/02_diagnostico_p1_p5.ipynb. El Módulo 2 importa este archivo.
"""

import pandas as pd

# Umbrales del enunciado del caso
UMBRAL_SOBREOFERTA = 0.5
SALUDABLE_MIN = 0.9
SALUDABLE_MAX = 1.2
UMBRAL_SATURACION = 1.8

# Intensidad de lluvia (mm/h). Los cortes son una propuesta inicial: validarlos en P2.
CORTES_LLUVIA = [-0.01, 0, 0.5, 2, 5, 8, float("inf")]
ETIQUETAS_LLUVIA = ["0", "0-0.5", "0.5-2", "2-5", "5-8", ">8"]
UMBRAL_EVENTO_LLUVIA_MM = 0.5     # por debajo es llovizna; validar en P2

CLAVES_BASE = ["zone", "hour", "day_type"]   # misma zona + misma hora + mismo tipo de día


def ratio_agregado(df):
    """Ratio de un grupo: suma de pedidos / suma de repartidores (no el promedio de ratios)."""
    return df["orders"].sum() / df["connected_rt"].sum()


def agregar_metricas(df):
    """Agrega a la tabla horaria las columnas derivadas del glosario."""
    df = df.copy()
    df["pedidos_en_riesgo"] = (df["orders"] - SALUDABLE_MAX * df["connected_rt"]).clip(lower=0)
    df["deficit_rt"] = (df["orders"] / SALUDABLE_MAX - df["connected_rt"]).clip(lower=0)
    df["rain_bin"] = pd.cut(df["precipitation_mm"], bins=CORTES_LLUVIA, labels=ETIQUETAS_LLUVIA)
    df["hay_lluvia"] = df["precipitation_mm"] >= UMBRAL_EVENTO_LLUVIA_MM
    return df


def agregar_base_seca(df, claves=CLAVES_BASE, columnas=("orders", "connected_rt", "ratio")):
    """Agrega columnas <col>_base = promedio en horas SIN lluvia con las mismas claves.

    Es la línea base contra la que se mide el efecto de la lluvia: controla la hora del día,
    la zona y el tipo de día (la lluvia cae sobre todo en horas pico; comparar sin controlar la hora exagera su efecto).
    """
    columnas = list(columnas)
    base = (
        df[df["precipitation_mm"] == 0]
        .groupby(claves)[columnas].mean()
        .add_suffix("_base")
        .reset_index()
    )
    return df.merge(base, on=claves, how="left")


def agregar_referencia_earnings(df, claves=("zone", "hour")):
    """Agrega earnings_ref (mediana en horas secas de la misma zona-hora) y la prima pagada.

    prima_mxn = (earnings - earnings_ref) * orders, solo cuando earnings > earnings_ref.
    Separa la tarifa normal (incluida la de hora pico) de un incentivo extra.
    """
    claves = list(claves)
    referencia = (
        df[df["precipitation_mm"] == 0]
        .groupby(claves)["earnings"].median()
        .rename("earnings_ref")
        .reset_index()
    )
    df = df.merge(referencia, on=claves, how="left")
    df["prima_unitaria"] = (df["earnings"] - df["earnings_ref"]).clip(lower=0)
    df["prima_mxn"] = (df["prima_unitaria"] * df["orders"]).round(2)
    return df


def identificar_eventos_lluvia(df, umbral_mm=UMBRAL_EVENTO_LLUVIA_MM):
    """Numera los eventos de lluvia: horas consecutivas (misma fecha) con precipitación >= umbral.

    En el histórico la lluvia es igual en las 14 zonas, así que el evento es de ciudad.
    Devuelve df con la columna evento_id (NaN si no hay evento).
    """
    horas = (
        df.groupby(["date", "hour"])["precipitation_mm"].max()
        .reset_index()
        .sort_values(["date", "hour"])
    )
    llueve = horas["precipitation_mm"] >= umbral_mm
    nuevo = llueve & ~(llueve.shift(fill_value=False) & (horas["date"] == horas["date"].shift()))
    horas["evento_id"] = nuevo.cumsum().where(llueve)
    return df.merge(horas[["date", "hour", "evento_id"]], on=["date", "hour"], how="left")
