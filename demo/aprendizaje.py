"""Lo que el sistema cree y cómo lo actualiza: Bayes normal-normal, con la tormenta como unidad.

Dos parámetros, sin mezclarlos:
- Δ flota con lluvia por zona (en log(1 + Δ)): solo aprende de horas con lluvia SIN pago extra.
- k (Δ flota por MXN extra, global): solo de horas CON pago extra, descontando el Δ zona estimado.
Además cuenta cuántas veces llegó la lluvia anunciada a 3 h (Beta-Binomial). Esa cifra solo se
informa: no cambia las decisiones del motor.

Nunca aprende del contrafactual ("sin actuar"): solo de lo observado.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np

Z90 = 1.645


@dataclass
class Normal:
    media: float
    var: float
    tormentas: int = 0

    def actualizar(self, observado: float, var_obs: float) -> None:
        precision = 1 / self.var + 1 / var_obs
        self.media = (self.media / self.var + observado / var_obs) / precision
        self.var = 1 / precision
        self.tormentas += 1

    def ic90(self) -> tuple[float, float]:
        sd = math.sqrt(self.var)
        return self.media - Z90 * sd, self.media + Z90 * sd


@dataclass
class Creencias:
    """Estado de conocimiento del sistema. La media de Δ zona está en log(1 + Δ)."""

    zona: dict[str, Normal]
    k: Normal
    llegadas_3h: list[int] = field(default_factory=lambda: [0, 0])  # [llegó, se cayó]

    def d_zona(self, zona: str) -> float:
        return math.exp(self.zona[zona].media) - 1

    def resumen(self) -> dict:
        llego, cayo = self.llegadas_3h
        return {
            "zonas": {
                z: {"d_flota": round(math.exp(n.media) - 1, 4),
                    "ic90": [round(math.exp(v) - 1, 4) for v in n.ic90()],
                    "tormentas": n.tormentas}
                for z, n in self.zona.items()
            },
            "k": {"valor": round(self.k.media, 5), "ic90": [round(v, 5) for v in self.k.ic90()],
                  "tormentas": self.k.tormentas},
            "pronostico_3h": {"llego": llego, "se_cayo": cayo,
                              "tasa": round((llego + 1) / (llego + cayo + 2), 2)},
        }


def creencias_desde_modulo1(refs, cal) -> Creencias:
    """A priori: media del Módulo 1; varianza desde la incertidumbre medida (calibracion.py)."""
    zonas = {}
    for zona, fila in refs.sensibilidad.iterrows():
        d = float(fila["d_repartidores"])
        sd_log = cal.sd_flota[zona] / (1 + d)
        zonas[zona] = Normal(math.log1p(d), sd_log ** 2)
    k_lo, k_hi = cal.k_ic90
    return Creencias(zona=zonas, k=Normal(float(refs.k), ((k_hi - k_lo) / (2 * Z90)) ** 2))


def creencias_sin_informacion(zonas: list[str], k: float) -> Creencias:
    """Arranque sin datos de la ciudad: Δ zona centrado en 0 con incertidumbre amplia."""
    return Creencias(zona={z: Normal(0.0, 0.5 ** 2) for z in zonas}, k=Normal(k, (k / 2) ** 2))


def var_tormenta(sigma_tormenta: float, sigma_hora: float, n_horas: int) -> float:
    """Varianza del promedio de una tormenta: el efecto común no se reduce con más horas."""
    return sigma_tormenta ** 2 + sigma_hora ** 2 / max(n_horas, 1)


def actualizar_zona(creencias: Creencias, zona: str, obs_log: list[float], sigma_t: float, sigma_h: float) -> None:
    """Cierra una tormenta sin pago en `zona`: un solo dato, el promedio de sus horas."""
    if obs_log:
        creencias.zona[zona].actualizar(float(np.mean(obs_log)), var_tormenta(sigma_t, sigma_h, len(obs_log)))


def actualizar_k(creencias: Creencias, obs_k: list[float], escala: list[float], sigma_t: float, sigma_h: float,
                 var_extra: list[float] | None = None) -> None:
    """Cierra un evento con pago: un solo dato, el promedio del k observado en sus horas-zona.

    La varianza suma el ruido de la tormenta (escalado por nivel / extra) y la incertidumbre del Δ zona
    estimado que se descontó (`var_extra`, tratada como común a todas las horas: conservador).
    """
    if obs_k:
        var = var_tormenta(sigma_t, sigma_h, len(obs_k)) * float(np.mean(escala)) ** 2
        if var_extra:
            var += float(np.mean(var_extra))
        creencias.k.actualizar(float(np.mean(obs_k)), var)


def refs_con_creencias(refs, creencias: Creencias):
    """Las tablas del Módulo 1 con lo que el sistema cree hoy: es lo que consume el motor real."""
    sens = refs.sensibilidad.copy()
    for zona in sens.index:
        sens.loc[zona, "d_repartidores"] = creencias.d_zona(zona)
    return replace(refs, sensibilidad=sens, k=float(creencias.k.media))
