"""Motor de decisión: proyecta el ratio con lluvia y calcula el pago recomendado.

Usa solo las tablas que exporta el Módulo 1 (data/insights). El modelo, en una línea por paso:

    Δrt          = (1 + Δrt_zona) · (1 + Δrt_tramo) / (1 + Δrt_media) − 1
    pedidos_proy = pedidos_base · (1 + Δped_tramo)
    ratio_proy   = pedidos_proy / (repartidores_base · (1 + Δrt))
    X            = tarifa_base (redondeada)
    Y            = tarifa_base + (pedidos_proy / (1.2 · repartidores_base) − 1 − Δrt) / k
    Y final      = entre X + 5 y 97 MXN

La base es la hora seca pagada a tarifa base (sin recargo de pico), la misma condición en la que
llovió sin bono. k es la respuesta de la flota a cada MXN extra, medida en horas con lluvia.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
import sys

import pandas as pd

REPO_DIR = Path(__file__).resolve().parents[2]
MODULO1_DIR = REPO_DIR / "modulo1_diagnostico"
MODULO1_SRC = MODULO1_DIR / "src"
if str(MODULO1_SRC) not in sys.path:
    sys.path.insert(0, str(MODULO1_SRC))

from metricas import CORTES_LLUVIA, ETIQUETAS_LLUVIA, HORAS_PICO, SALUDABLE_MAX, UMBRAL_SATURACION  # noqa: E402

MIN_PEDIDOS_ALERTA = 3.0     # de madrugada un ratio alto con 1-2 pedidos es ruido (P1)
UMBRAL_RATIO_ALERTA = 1.5    # backtest: misma detección que 1.35 (97 %) con 11 alertas menos; 100 % con ratio real > 1.2
UMBRAL_CRITICO = 2.4
PRIMA_MIN_MXN = 5            # un bono menor no mueve la flota de forma medible (P4)
EARNINGS_MAX_MXN = 97        # máximo pagado en el histórico: no se extrapola más allá
LLUVIA_ZONA_CRITICA_MM = 2.0  # en zonas Críticas el modelo subestima: 12 de 16 horas-zona se saturaron

# Lluvia mínima (mm/h) para evaluar, por sensibilidad de zona y franja (pico / valle).
UMBRALES_LLUVIA_MM = {
    ("Crítica", True): 0.5,
    ("Crítica", False): 0.5,
    ("Alta", True): 0.5,
    ("Alta", False): 2.0,
    ("Normal", True): 0.5,
    ("Normal", False): 5.0,
}

ORDEN_RIESGO = {"BAJO": 1, "MEDIO": 2, "ALTO": 3, "CRÍTICO": 4}

logger = logging.getLogger("rappi.modulo2.reglas")


class ErrorConfiguracionMotor(RuntimeError):
    """Faltan las tablas del Módulo 1."""


@dataclass(frozen=True)
class ReferenciasModulo1:
    """Tablas del Módulo 1 y los dos parámetros globales del modelo."""

    catalogo: pd.DataFrame
    base_operativa: pd.DataFrame
    efecto_bin: pd.DataFrame
    sensibilidad: pd.DataFrame
    k: float            # Δrepartidores por cada MXN sobre la tarifa base
    d_rt_media: float   # Δrepartidores medio con lluvia sin bono (normaliza zona × tramo)


def cargar_referencias(modulo1_dir: Path = MODULO1_DIR) -> ReferenciasModulo1:
    """Carga catálogo e insights del Módulo 1."""
    insights = modulo1_dir / "data" / "insights"
    rutas = {
        "catalogo": modulo1_dir / "data" / "processed" / "zones_catalog_enriched.csv",
        "base": insights / "base_operativa_zona_hora.csv",
        "efecto": insights / "efecto_lluvia_bin.csv",
        "sensibilidad": insights / "sensibilidad_zona.csv",
        "respuesta": insights / "respuesta_earnings.csv",
    }
    faltantes = [str(r) for r in rutas.values() if not r.exists()]
    if faltantes:
        raise ErrorConfiguracionMotor(
            f"Faltan insumos del Módulo 1: {faltantes}. "
            "Ejecuta primero `python modulo1_diagnostico/src/etl.py` y el notebook 02."
        )
    efecto = pd.read_csv(rutas["efecto"], dtype={"rain_bin": str})
    respuesta = pd.read_csv(rutas["respuesta"])
    # Media ponderada por horas-zona = media de Δrt en todas las horas con lluvia sin bono.
    d_rt_media = float((efecto["d_repartidores"] * efecto["horas_zona"]).sum() / efecto["horas_zona"].sum())
    return ReferenciasModulo1(
        catalogo=pd.read_csv(rutas["catalogo"]).set_index("zone"),
        base_operativa=pd.read_csv(rutas["base"]).set_index(["zone", "hour", "day_type"]),
        efecto_bin=efecto.set_index("rain_bin"),
        sensibilidad=pd.read_csv(rutas["sensibilidad"]).set_index("zone"),
        k=float(respuesta["pendiente_rt_por_mxn"].iloc[0]),
        d_rt_media=d_rt_media,
    )


def asignar_rain_bin(precipitacion_mm: float) -> str:
    """Tramo de lluvia con los mismos cortes del Módulo 1."""
    if precipitacion_mm <= 0:
        return "0"
    return str(pd.cut([precipitacion_mm], bins=CORTES_LLUVIA, labels=ETIQUETAS_LLUVIA)[0])


def umbral_lluvia_zona(nivel_sensibilidad: str, hora: int) -> float:
    """Lluvia mínima (mm/h) para evaluar la zona a esa hora."""
    return UMBRALES_LLUVIA_MM[(nivel_sensibilidad, hora in HORAS_PICO)]


def clasificar_riesgo(ratio_proy: float, nivel_sensibilidad: str = "Normal", lluvia_mm: float = 0.0) -> str:
    """BAJO < 1.5 ≤ MEDIO < 1.8 ≤ ALTO < 2.4 ≤ CRÍTICO; zona Crítica con ≥ 2 mm/h es al menos ALTO."""
    if ratio_proy >= UMBRAL_CRITICO:
        riesgo = "CRÍTICO"
    elif ratio_proy >= UMBRAL_SATURACION:
        riesgo = "ALTO"
    elif ratio_proy >= UMBRAL_RATIO_ALERTA:
        riesgo = "MEDIO"
    else:
        riesgo = "BAJO"
    if nivel_sensibilidad == "Crítica" and lluvia_mm >= LLUVIA_ZONA_CRITICA_MM and ORDEN_RIESGO[riesgo] < 3:
        riesgo = "ALTO"
    return riesgo


def calcular_pago(pedidos_proy: float, rt_base: float, d_rt: float, tarifa_base: float, k: float) -> dict:
    """Pago Y que lleva el ratio proyectado a 1.2, acotado entre X + 5 y el máximo histórico."""
    x = int(round(tarifa_base))
    y_calculado = tarifa_base + (pedidos_proy / (SALUDABLE_MAX * rt_base) - 1 - d_rt) / k
    y = int(min(EARNINGS_MAX_MXN, max(x + PRIMA_MIN_MXN, round(y_calculado))))
    ratio_con_accion = pedidos_proy / (rt_base * (1 + d_rt + k * (y - tarifa_base)))
    return {
        "earnings_actual_mxn": x,
        "earnings_recomendado_mxn": y,
        "prima_mxn": float(y - x),
        "y_calculado_mxn": round(float(y_calculado), 1),
        "y_con_tope": bool(y_calculado > EARNINGS_MAX_MXN),
        "ratio_con_accion": round(float(ratio_con_accion), 2),
    }


def proyectar_hora(fila: pd.Series, refs: ReferenciasModulo1, horizonte_h: int) -> dict:
    """Proyecta una zona-hora: ratio, pedidos en riesgo, nivel y pago recomendado."""
    zona, hora, day_type = fila["zone"], int(fila["hour"]), fila["day_type"]
    lluvia_mm = float(fila["precipitation_mm"])
    base = refs.base_operativa.loc[(zona, hora, day_type)]
    sens = refs.sensibilidad.loc[zona]
    nivel = str(sens["nivel_sensibilidad"])
    rain_bin = asignar_rain_bin(lluvia_mm)

    if rain_bin == "0":
        d_ped, d_rt = 0.0, 0.0
    else:
        ef = refs.efecto_bin.loc[rain_bin]
        d_ped = float(ef["d_pedidos"])
        d_rt = (1 + float(sens["d_repartidores"])) * (1 + float(ef["d_repartidores"])) / (1 + refs.d_rt_media) - 1

    pedidos_base = float(base["pedidos_base"])
    rt_base = float(base["repartidores_base"])
    tarifa_base = float(base["tarifa_base"])
    pedidos_proy = pedidos_base * (1 + d_ped)
    rt_proy = rt_base * (1 + d_rt)
    ratio_proy = pedidos_proy / rt_proy if rt_proy > 0 else 0.0

    riesgo = clasificar_riesgo(ratio_proy, nivel, lluvia_mm)
    dispara = (
        lluvia_mm >= umbral_lluvia_zona(nivel, hora)
        and pedidos_proy >= MIN_PEDIDOS_ALERTA
        and riesgo != "BAJO"
    )
    pago = calcular_pago(pedidos_proy, rt_base, d_rt, tarifa_base, refs.k)
    if not dispara:
        pago.update(earnings_recomendado_mxn=pago["earnings_actual_mxn"], prima_mxn=0.0)

    return {
        "zona": zona,
        "timestamp": pd.Timestamp(fila["timestamp"]),
        "hora": hora,
        "day_type": day_type,
        "horizonte_h": horizonte_h,
        "precipitation_mm": round(lluvia_mm, 2),
        "rain_bin": rain_bin,
        "nivel_sensibilidad": nivel,
        "ratio_base": round(float(base["ratio_base"]), 2),
        "ratio_proyectado": round(ratio_proy, 2),
        "pedidos_proyectados": round(pedidos_proy, 1),
        "rt_proyectados": round(rt_proy, 1),
        "pedidos_en_riesgo_proy": round(max(0.0, pedidos_proy - SALUDABLE_MAX * rt_proy), 1),
        "deficit_rt_proy": round(max(0.0, pedidos_proy / SALUDABLE_MAX - rt_proy), 1),
        "riesgo": riesgo,
        "dispara": dispara,
        **pago,
        "d_ratio_historico": round(float(sens["d_ratio"]), 2),
        "d_pedidos_pct": round(d_ped * 100, 1),
        "d_repartidores_pct": round(d_rt * 100, 1),
        "pct_saturadas_historico": round(float(sens["pct_saturadas_lluvia"]) * 100, 1),
    }


def seleccionar_zonas_secundarias(
    zona: str,
    proyecciones_por_zona: dict[str, dict],
    refs: ReferenciasModulo1,
    max_zonas: int = 2,
) -> list[str]:
    """Zonas vecinas más comprometidas; si faltan, las más sensibles de la ciudad."""
    vecinas = [v.strip() for v in str(refs.catalogo.loc[zona, "neighbor_zones"]).split("|")]
    vecinas = [v for v in vecinas if v and v != zona]

    def clave(z: str) -> tuple[float, float]:
        return (proyecciones_por_zona.get(z, {}).get("ratio_proyectado", 0.0), float(refs.sensibilidad.loc[z, "d_ratio"]))

    ordenadas = sorted(vecinas, key=clave, reverse=True)
    if len(ordenadas) < max_zonas:
        resto = [z for z in refs.sensibilidad.sort_values("d_ratio", ascending=False).index if z != zona and z not in ordenadas]
        ordenadas.extend(resto[: max_zonas - len(ordenadas)])
    return ordenadas[:max_zonas]


def elegir_objetivo(proyecciones: list[dict]) -> dict | None:
    """Elige la hora que manda en la alerta de una zona.

    Horizonte 0-2 (la hora en curso y las dos siguientes) es acción inmediata;
    horizonte 3 es pre-alerta. Dentro de la acción inmediata manda la hora con mayor ratio.
    """
    inmediatas = [p for p in proyecciones if p["horizonte_h"] <= 2 and p["dispara"]]
    if inmediatas:
        objetivo = max(inmediatas, key=lambda p: (p["ratio_proyectado"], p["precipitation_mm"]))
        horizonte_max = max(p["horizonte_h"] for p in inmediatas)
        ventana = {0: "en la hora en curso", 1: "en la próxima hora"}.get(horizonte_max, "en las próximas 2 horas")
        lluvia = max(p["precipitation_mm"] for p in proyecciones if p["horizonte_h"] <= 2)
        # P5: el pago solo mueve la flota en la misma hora (sin efecto rezagado).
        # Se decide ya, pero el pago rige desde la primera hora en riesgo, no antes.
        primera = min(inmediatas, key=lambda p: p["horizonte_h"])
        if primera["horizonte_h"] == 0:
            ventana_accion = "en los próximos 30 min"
        else:
            ventana_accion = f"desde las {primera['hora']:02d}:00 (programarlo en los próximos 30 min)"
        return {"proy": objetivo, "tipo": "ACCION_INMEDIATA", "ventana_texto": ventana,
                "ventana_accion": ventana_accion, "lluvia": lluvia,
                "aplicar_desde": primera["timestamp"].strftime("%Y-%m-%d %H:%M"),
                # X es la tarifa vigente cuando empieza el pago, no la de la hora más crítica.
                "x_desde": primera["earnings_actual_mxn"]}
    t3 = [p for p in proyecciones if p["horizonte_h"] == 3 and p["dispara"]]
    if t3:
        p = t3[0]
        return {"proy": p, "tipo": "PRE_ALERTA_MONITOREO", "ventana_texto": "en 3 horas",
                "ventana_accion": f"confirmar en 60 min (para las {p['hora']:02d}:00 h)",
                "lluvia": p["precipitation_mm"], "aplicar_desde": p["timestamp"].strftime("%Y-%m-%d %H:%M")}
    return None


def construir_alerta(zona: str, eleccion: dict, secundarias: list[str]) -> dict:
    """Arma el diccionario de alerta que consumen la deduplicación y el agente."""
    p = eleccion["proy"]
    # Y se calcula con la hora más crítica; X es la tarifa de la hora desde la que rige el pago.
    x = eleccion.get("x_desde", p["earnings_actual_mxn"])
    y = int(min(EARNINGS_MAX_MXN, max(p["earnings_recomendado_mxn"], x + PRIMA_MIN_MXN)))
    if eleccion["tipo"] == "ACCION_INMEDIATA":
        accion = f"subir earnings de {x} a {y} MXN {eleccion['ventana_accion']}"
    else:
        accion = (f"pre-alerta (3h): mantener {x} MXN por ahora y preparar ajuste a {y} MXN "
                  f"para las {p['hora']:02d}:00 h si persiste el pronóstico")
    if p["y_con_tope"]:
        accion += f"; aun con el máximo histórico el ratio queda en ~{p['ratio_con_accion']:.1f}"
    return {
        "zona": zona,
        "nivel_sensibilidad": p["nivel_sensibilidad"],
        "tipo_alerta": eleccion["tipo"],
        "hora_objetivo": p["timestamp"].strftime("%Y-%m-%d %H:%M"),
        "horizonte_horas": p["horizonte_h"],
        "ventana_texto": eleccion["ventana_texto"],
        "precipitacion_esperada_mm": round(eleccion["lluvia"], 1),
        "rain_bin": p["rain_bin"],
        "riesgo": p["riesgo"],
        "ratio_base": p["ratio_base"],
        "ratio_proyectado": p["ratio_proyectado"],
        "ratio_con_accion": p["ratio_con_accion"],
        "pedidos_proyectados": p["pedidos_proyectados"],
        "pedidos_en_riesgo_proy": p["pedidos_en_riesgo_proy"],
        "deficit_rt_proy": p["deficit_rt_proy"],
        "earnings_actual_mxn": x,
        "earnings_recomendado_mxn": y,
        "y_con_tope": p["y_con_tope"],
        "prima_mxn": float(y - x),
        "accion_recomendada": accion,
        "ventana_accion": eleccion["ventana_accion"],
        "aplicar_desde": eleccion["aplicar_desde"],
        "zonas_secundarias": secundarias,
        "es_escalamiento": False,
        "evidencia_historica": {
            "d_ratio_historico": p["d_ratio_historico"],
            "d_pedidos_pct": p["d_pedidos_pct"],
            "d_repartidores_pct": p["d_repartidores_pct"],
            "pct_saturadas_historico": p["pct_saturadas_historico"],
        },
    }


def evaluar_pronostico(
    pronostico: pd.DataFrame,
    momento_ref: pd.Timestamp,
    refs: ReferenciasModulo1 | None = None,
) -> list[dict]:
    """Evalúa la hora en curso y las 3 siguientes por zona; devuelve alertas ordenadas por urgencia."""
    refs = refs if refs is not None else cargar_referencias()
    ref_hora = pd.Timestamp(momento_ref).floor("h")

    df = pronostico.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["horizonte_h"] = ((df["timestamp"] - ref_hora).dt.total_seconds() // 3600).astype(int)
    ventana = df[df["horizonte_h"].between(0, 3)].sort_values(["zone", "horizonte_h"])

    por_zona: dict[str, list[dict]] = {}
    for row in ventana.to_dict(orient="records"):
        proy = proyectar_hora(pd.Series(row), refs, int(row["horizonte_h"]))
        por_zona.setdefault(proy["zona"], []).append(proy)
    peor = {z: max(ps, key=lambda p: p["ratio_proyectado"]) for z, ps in por_zona.items()}

    alertas = []
    for zona, proyecciones in por_zona.items():
        eleccion = elegir_objetivo(proyecciones)
        if eleccion:
            alertas.append(construir_alerta(zona, eleccion, seleccionar_zonas_secundarias(zona, peor, refs)))

    alertas.sort(key=lambda a: (a["tipo_alerta"] != "ACCION_INMEDIATA", -ORDEN_RIESGO[a["riesgo"]], -a["ratio_proyectado"]))
    return alertas
