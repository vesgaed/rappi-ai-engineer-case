"""Incertidumbre medida en el Módulo 1, calculada en solo lectura para el simulador.

- Δ flota con lluvia por zona: su error estándar, con bootstrap por evento de lluvia
  (la unidad independiente es la tormenta, no la hora). `sensibilidad_zona.csv` trae el IC del
  Δ ratio, no el de la flota, por eso se calcula aquí sin tocar ningún archivo del Módulo 1.
- Ruido del modelo en dos niveles (en log de repartidores): un efecto por tormenta y zona, y un
  ruido por hora. Se estiman de los residuos del mismo modelo que usa el motor.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

import _rutas
import metricas
import reglas

logger = logging.getLogger("rappi.demo.calibracion")

SD_FLOTA_RESPALDO = 0.06
SIGMA_TORMENTA_RESPALDO = 0.10
SIGMA_HORA_RESPALDO = 0.15


@dataclass(frozen=True)
class Calibracion:
    sd_flota: dict[str, float]   # error estándar del Δ flota medio por zona (escala Δ)
    sigma_tormenta: float        # desviación del efecto por tormenta (log repartidores)
    sigma_hora: float            # desviación del ruido por hora (log repartidores)
    k_ic90: tuple[float, float]  # IC 90 % de la respuesta al pago (Δ flota por MXN)
    tormentas_por_zona: int


def _horas_lluvia_sin_bono(refs: reglas.ReferenciasModulo1) -> pd.DataFrame:
    ops = (
        pd.read_csv(_rutas.MODULO1_DIR / "data" / "processed" / "operations_hourly_enriched.csv")
        .pipe(metricas.agregar_metricas)
        .pipe(metricas.agregar_base_comparable)
        .pipe(metricas.identificar_eventos_lluvia)
    )
    lluvia = ops[ops["hay_lluvia"] & (ops["prima_unitaria"] < reglas.PRIMA_MIN_MXN)].copy()
    lluvia = lluvia[lluvia["rain_bin"].astype(str).isin(refs.efecto_bin.index)]
    ef = refs.efecto_bin.loc[lluvia["rain_bin"].astype(str), "d_repartidores"].to_numpy()
    dz = refs.sensibilidad.loc[lluvia["zone"], "d_repartidores"].to_numpy()
    d_modelo = (1 + dz) * (1 + ef) / (1 + refs.d_rt_media) - 1
    lluvia["residuo_log"] = np.log(lluvia["connected_rt"] / (lluvia["rt_base"] * (1 + d_modelo)))
    return lluvia


@lru_cache(maxsize=1)
def calcular_calibracion(semilla: int = 20261216, repeticiones: int = 400) -> Calibracion:
    refs = reglas.cargar_referencias()
    resp = pd.read_csv(_rutas.MODULO1_DIR / "data" / "insights" / "respuesta_earnings.csv").iloc[0]
    k_ic = (float(resp["pendiente_ic90_bajo"]), float(resp["pendiente_ic90_alto"]))
    try:
        horas = _horas_lluvia_sin_bono(refs)
    except (OSError, KeyError, ValueError) as exc:
        logger.warning("Calibración con valores de respaldo (no se pudieron leer las horas de lluvia): %s", exc)
        return Calibracion({z: SD_FLOTA_RESPALDO for z in refs.sensibilidad.index},
                           SIGMA_TORMENTA_RESPALDO, SIGMA_HORA_RESPALDO, k_ic, 0)

    rng = np.random.default_rng(semilla)
    sd_flota: dict[str, float] = {}
    for zona, g in horas.groupby("zone"):
        por_evento = g.groupby("evento_id")["d_rt"].mean().to_numpy()
        if len(por_evento) < 2:
            sd_flota[zona] = SD_FLOTA_RESPALDO
            continue
        muestras = rng.choice(por_evento, size=(repeticiones, len(por_evento)), replace=True).mean(axis=1)
        sd_flota[zona] = float(np.std(muestras, ddof=1))
    for zona in refs.sensibilidad.index:
        sd_flota.setdefault(zona, SD_FLOTA_RESPALDO)

    grupos = horas.groupby(["zone", "evento_id"])["residuo_log"]
    medias, varianzas, tamanos = grupos.mean(), grupos.var(ddof=1), grupos.size()
    validos = tamanos >= 2
    sigma_hora2 = float(np.average(varianzas[validos], weights=tamanos[validos] - 1)) if validos.any() else SIGMA_HORA_RESPALDO ** 2
    sigma_tormenta2 = max(float(medias.var(ddof=1)) - sigma_hora2 * float((1 / tamanos).mean()), 0.0)
    if sigma_tormenta2 == 0:
        logger.warning("σ_tormenta medida es 0: se usa el respaldo %.2f", SIGMA_TORMENTA_RESPALDO)
    return Calibracion(
        sd_flota=sd_flota,
        sigma_tormenta=round(float(np.sqrt(sigma_tormenta2)), 4) or SIGMA_TORMENTA_RESPALDO,
        sigma_hora=round(float(np.sqrt(sigma_hora2)), 4),
        k_ic90=k_ic,
        tormentas_por_zona=int(horas.groupby("zone")["evento_id"].nunique().min()),
    )
