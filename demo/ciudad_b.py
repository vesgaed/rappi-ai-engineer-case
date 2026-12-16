"""Escalamiento a otras ciudades · demostración con datos simulados ("Ciudad B").

Una ciudad nueva no tiene las mismas zonas que Monterrey, así que no se transfiere zona por zona.
Lo transferible es la distribución de Monterrey: cuánto se va la flota con lluvia en una zona
típica y cuánto varía entre zonas (media y varianza de sus 14 zonas, más su error de estimación).
Ese es el a priori "con Monterrey". Se compara contra arrancar sin información (media 0, desviación 0.5).

Para no contar la historia de un solo sorteo, se repite con `REPLICAS` ciudades simuladas y se
grafica el error medio con su banda p10–p90. Dos casos:

- "parecida": las zonas de Ciudad B salen de la misma distribución que las de Monterrey.
  Por construcción el a priori está bien centrado; muestra cuánto ahorra arrancar con él.
- "distinta": la flota reacciona a la mitad. El a priori está mal centrado; se ve en qué tormentas
  ayuda, desde cuándo estorba y cuánto tarda en dejar de importar.

Cada tormenta aporta un dato por zona con varianza σ_tormenta² + σ_hora²/3 (la misma
actualización normal-normal de aprendizaje.py, vectorizada). Escribe solo en demo/datos_simulados/.
"""

from __future__ import annotations

import json
import math

import numpy as np

import _rutas
import aprendizaje

HORAS_POR_TORMENTA = 3
REPLICAS = 200
COSTO_POR_ALERTA_USD = 0.0002  # medido con Haiku, el modelo por defecto (Módulo 3)
ALERTAS_POR_DIA_SUPUESTO = 40  # supuesto de volumen, no medido


def prior_poblacional(refs, cal) -> tuple[float, float, float]:
    """(media, varianza entre zonas, varianza del a priori) en log(1 + Δ flota), desde el Módulo 1."""
    d = refs.sensibilidad["d_repartidores"].astype(float)
    logs = np.log1p(d.to_numpy())
    se_log = np.array([cal.sd_flota[z] / (1 + float(d[z])) for z in d.index])
    entre = float(np.var(logs, ddof=1))
    return float(np.mean(logs)), entre, entre + float(np.mean(se_log ** 2))


def _primera_ventaja_persistente(con: list[float], sin: list[float]) -> int | None:
    """Primera tormenta (≥ 1) desde la cual arrancar sin información es mejor en todas las siguientes."""
    for t in range(1, len(con)):
        if all(s < c for c, s in zip(con[t:], sin[t:])):
            return t
    return None


def correr_ciudad_b(refs, cal, caso: str = "parecida", n_tormentas: int = 12, semilla: int = 11,
                    guardar: bool = True, replicas: int = REPLICAS) -> dict:
    if caso not in ("parecida", "distinta"):
        raise ValueError("caso debe ser 'parecida' o 'distinta'")
    n_tormentas = max(1, min(int(n_tormentas), 60))
    n_zonas = len(refs.sensibilidad)
    mu, var_entre, var_prior = prior_poblacional(refs, cal)
    var_obs = aprendizaje.var_tormenta(cal.sigma_tormenta, cal.sigma_hora, HORAS_POR_TORMENTA)
    rng = np.random.default_rng([semilla, 0 if caso == "parecida" else 1])

    real = np.expm1(rng.normal(mu, math.sqrt(var_entre), (replicas, n_zonas)))
    if caso == "distinta":
        real = real / 2
    log_real = np.log1p(real)
    arranques = {"con_monterrey": (mu, var_prior), "sin_informacion": (0.0, 0.5 ** 2)}
    estado = {k: [np.full_like(real, m), np.full_like(real, v)] for k, (m, v) in arranques.items()}
    errores = {k: np.zeros((replicas, n_tormentas + 1)) for k in arranques}

    def medir(t: int) -> None:
        for k, (media, _) in estado.items():
            errores[k][:, t] = np.abs(np.expm1(media) - real).mean(axis=1)

    medir(0)
    for t in range(1, n_tormentas + 1):
        obs = log_real + rng.normal(0, math.sqrt(var_obs), real.shape)
        for media_var in estado.values():
            media, var = media_var
            precision = 1 / var + 1 / var_obs
            media_var[0] = (media / var + obs / var_obs) / precision
            media_var[1] = np.full_like(var, 1 / precision)
        medir(t)

    serie = []
    for t in range(n_tormentas + 1):
        fila = {"tormenta": t}
        for k, e in errores.items():
            fila[k] = round(float(e[:, t].mean()), 4)
            fila[f"{k}_p10"], fila[f"{k}_p90"] = (round(float(v), 4) for v in np.percentile(e[:, t], [10, 90]))
        serie.append(fila)
    con = [f["con_monterrey"] for f in serie]
    sin = [f["sin_informacion"] for f in serie]
    resultado = {
        "caso": caso,
        "n_tormentas": n_tormentas,
        "replicas": replicas,
        "semilla": semilla,
        "serie": serie,
        "tormentas_en_que_monterrey_es_mejor": [t for t in range(1, n_tormentas + 1) if con[t] < sin[t]],
        "desde_que_tormenta_sin_informacion_es_mejor": _primera_ventaja_persistente(con, sin),
        "prior_monterrey": {"d_flota_tipica": round(math.expm1(mu), 3), "sd_log": round(math.sqrt(var_prior), 3)},
        "costo_ia_100_ciudades_usd_dia": round(100 * ALERTAS_POR_DIA_SUPUESTO * COSTO_POR_ALERTA_USD, 2),
        "nota": (f"Datos simulados: {replicas} ciudades por caso. Ruido calibrado con los residuos del Módulo 1; "
                 "una tormenta = 3 horas de lluvia sin pago. Las zonas de un mismo evento se tratan como independientes "
                 "(simplificación: en el histórico la lluvia es de ciudad)."),
    }
    if guardar:
        destino = _rutas.DATOS_SIMULADOS / "ciudad_b"
        destino.mkdir(parents=True, exist_ok=True)
        (destino / f"ciudad_b_{caso}.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    return resultado
