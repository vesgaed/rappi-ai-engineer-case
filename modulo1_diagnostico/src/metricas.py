"""Definiciones operacionales compartidas por el Módulo 1 (diagnóstico) y el Módulo 2 (motor).

Todas las cifras del análisis se calculan con estas funciones para que sean consistentes.
Glosario en modulo1_diagnostico/02_diagnostico_p1_p5.ipynb.
"""

import pandas as pd

# Umbrales del enunciado del caso
UMBRAL_SOBREOFERTA = 0.5
SALUDABLE_MIN = 0.9
SALUDABLE_MAX = 1.2
UMBRAL_SATURACION = 1.8

# Intensidad de lluvia (mm/h)
CORTES_LLUVIA = [-0.01, 0, 0.5, 2, 5, 8, float("inf")]
ETIQUETAS_LLUVIA = ["0", "0-0.5", "0.5-2", "2-5", "5-8", ">8"]
UMBRAL_EVENTO_LLUVIA_MM = 0.5     # por debajo es llovizna sin efecto relevante (P2)

HORAS_PICO = (12, 13, 14, 19, 20, 21)   # horas con ratio agregado > 1.2 en seco (contexto del notebook)

# En pico seco conviven dos tarifas: ~54.5 MXN (sin recargo) y ~72.6 MXN (con recargo).
# No hay ningún registro entre 60 y 65 MXN, así que 62 separa ambos grupos.
TARIFA_BASE_MAX_MXN = 62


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
    df["pico"] = df["hour"].isin(HORAS_PICO)
    return df


def tablas_base_comparable(df):
    """Devuelve (pedidos, flota): la condición seca y SIN recargo contra la que se mide todo cambio.

    - pedidos: media de pedidos en seco por zona + hora + tipo de día (la demanda no depende de la tarifa).
    - flota: media de repartidores y mediana de earnings en seco con tarifa base (<= 62 MXN) por zona + hora.
      No se separa por tipo de día: la flota a tarifa base es igual entre semana y fin de semana,
      y así cada celda tiene al menos 6 observaciones.
    """
    seco = df[df["precipitation_mm"] == 0]
    pedidos = seco.groupby(["zone", "hour", "day_type"])["orders"].mean().rename("pedidos_base").reset_index()
    flota = (
        seco[seco["earnings"] <= TARIFA_BASE_MAX_MXN]
        .groupby(["zone", "hour"])
        .agg(rt_base=("connected_rt", "mean"), tarifa_base=("earnings", "median"))
        .reset_index()
    )
    return pedidos, flota


def agregar_base_comparable(df):
    """Agrega la base comparable y los cambios contra ella.

    Por qué: si la base promedia horas con y sin recargo, una hora lluviosa pagada a tarifa base
    parece haber perdido más flota de la que realmente perdió por la lluvia.

    Columnas nuevas: pedidos_base, rt_base, tarifa_base, ratio_base, d_pedidos, d_rt, d_ratio,
    extra (MXN sobre la tarifa base), prima_unitaria (extra >= 0) y prima_mxn (prima x pedidos).
    """
    pedidos, flota = tablas_base_comparable(df)
    df = df.merge(pedidos, on=["zone", "hour", "day_type"], how="left").merge(flota, on=["zone", "hour"], how="left")
    df["ratio_base"] = df["pedidos_base"] / df["rt_base"]
    df["d_pedidos"] = df["orders"] / df["pedidos_base"] - 1
    df["d_rt"] = df["connected_rt"] / df["rt_base"] - 1
    df["d_ratio"] = df["ratio"] - df["ratio_base"]
    df["extra"] = df["earnings"] - df["tarifa_base"]
    df["prima_unitaria"] = df["extra"].clip(lower=0)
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
