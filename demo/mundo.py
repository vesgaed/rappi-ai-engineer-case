"""El mundo oculto: los parámetros reales de la simulación y el resultado de cada hora.

El mundo sortea sus parámetros dentro de la incertidumbre medida en el Módulo 1 y nunca usa los
que cree el sistema (si los usara, el aprendizaje sería circular). El resultado de cada hora usa
la misma fórmula que el motor, con el Δ zona del mundo en lugar del estimado:

    Δrt = (1 + Δzona)(1 + Δtramo) / (1 + Δmedia) − 1
    pedidos      = base × (1 + Δpedidos del tramo)
    repartidores = base × (1 + Δrt + k × extra) × e^(ruido)

El ruido se aplica una sola vez (a los repartidores, y por lo tanto al ratio), en dos niveles:
un efecto por tormenta y zona, más un ruido por hora. Es determinista por (semilla, zona, hora):
el contrafactual "sin actuar" usa exactamente el mismo ruido.
"""

from __future__ import annotations

import math
import zlib
from dataclasses import dataclass

import numpy as np
import pandas as pd

import _rutas  # noqa: F401
import reglas
from clima import _tipo_dia

UMBRAL_LLUVIA_MM = 0.5   # mismo umbral de evento que el Módulo 1


@dataclass(frozen=True)
class Mundo:
    semilla: int
    d_zona: dict[str, float]      # Δ flota real con lluvia, por zona
    k: float                      # respuesta real al pago
    confiabilidad_3h: float       # prob. de que llegue la lluvia anunciada a 3 h (supuesto)
    sigma_tormenta: float
    sigma_hora: float
    nombre: str = "Monterrey"


def _rng(*partes: object) -> np.random.Generator:
    """Generador determinista a partir de cualquier combinación de semillas y textos."""
    return np.random.default_rng([zlib.crc32(str(p).encode("utf-8")) for p in partes])


def sortear_mundo(refs, cal, semilla: int, confiabilidad: float | None = None,
                  d_zona_fija: dict[str, float] | None = None, nombre: str = "Monterrey") -> Mundo:
    """Sortea el mundo dentro del IC 90 % de cada parámetro medido en el Módulo 1."""
    rng = _rng("mundo", semilla)
    d_zona = {}
    for zona, fila in refs.sensibilidad.iterrows():
        media = float(fila["d_repartidores"])
        sd = cal.sd_flota[zona]
        d_zona[zona] = float(np.clip(media + rng.normal(0, sd), media - 1.645 * sd, media + 1.645 * sd))
    if d_zona_fija:
        d_zona.update(d_zona_fija)
    k_lo, k_hi = cal.k_ic90
    return Mundo(
        semilla=semilla,
        d_zona=d_zona,
        k=float(rng.uniform(k_lo, k_hi)),
        confiabilidad_3h=float(confiabilidad if confiabilidad is not None else rng.uniform(0.6, 0.9)),
        sigma_tormenta=cal.sigma_tormenta,
        sigma_hora=cal.sigma_hora,
        nombre=nombre,
    )


def ruido_log(mundo: Mundo, zona: str, ts: pd.Timestamp, tormenta_id: int | None) -> float:
    """Ruido de una zona-hora: efecto de la tormenta (si la hay) + ruido propio de la hora."""
    hora = float(_rng("hora", mundo.semilla, zona, pd.Timestamp(ts).strftime("%Y%m%d%H")).normal(0, mundo.sigma_hora))
    if tormenta_id is None:
        return hora
    return hora + float(_rng("tormenta", mundo.semilla, zona, tormenta_id).normal(0, mundo.sigma_tormenta))


def llega_lluvia_3h(mundo: Mundo, zona: str, ts: pd.Timestamp) -> bool:
    """¿Llega la lluvia anunciada a 3 h para esa zona-hora? Determinista por semilla."""
    return bool(_rng("llega", mundo.semilla, zona, pd.Timestamp(ts).strftime("%Y%m%d%H")).uniform() < mundo.confiabilidad_3h)


def delta_flota(d_zona: float, rain_bin: str, refs) -> tuple[float, float]:
    """(Δ pedidos, Δ repartidores) de una zona con la lluvia de ese tramo: la fórmula del motor."""
    if rain_bin == "0":
        return 0.0, 0.0
    ef = refs.efecto_bin.loc[rain_bin]
    d_rt = (1 + d_zona) * (1 + float(ef["d_repartidores"])) / (1 + refs.d_rt_media) - 1
    return float(ef["d_pedidos"]), d_rt


def resultado_hora(mundo: Mundo, refs, zona: str, ts: pd.Timestamp, lluvia_mm: float, extra_mxn: float,
                   eps: float, choque_rt: float = 0.0, choque_pedidos: float = 0.0) -> dict:
    """Lo que pasa de verdad en una zona-hora, con un pago extra dado (0 = sin actuar)."""
    ts = pd.Timestamp(ts)
    base = refs.base_operativa.loc[(zona, int(ts.hour), _tipo_dia(ts))]
    rain_bin = reglas.asignar_rain_bin(lluvia_mm)
    d_ped, d_rt = delta_flota(mundo.d_zona[zona], rain_bin, refs)
    pedidos = float(base["pedidos_base"]) * (1 + d_ped) * (1 + choque_pedidos)
    nivel = max(0.05, 1 + d_rt + mundo.k * max(extra_mxn, 0.0))
    repartidores = float(base["repartidores_base"]) * nivel * (1 + choque_rt) * math.exp(eps)
    return {
        "pedidos": round(pedidos, 2),
        "repartidores": round(repartidores, 2),
        "ratio": round(pedidos / repartidores, 2) if repartidores > 0 else 0.0,
        "tarifa_base": float(base["tarifa_base"]),
        "repartidores_base": float(base["repartidores_base"]),
        "rain_bin": rain_bin,
    }
