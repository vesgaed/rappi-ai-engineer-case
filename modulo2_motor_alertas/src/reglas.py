"""Motor de decisión operacional conectado a las tablas puente del Módulo 1."""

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

from metricas import CORTES_LLUVIA, ETIQUETAS_LLUVIA, SALUDABLE_MAX, UMBRAL_SATURACION  # noqa: E402

HORAS_PICO = frozenset({12, 13, 14, 19, 20, 21})
MIN_PEDIDOS_ALERTA = 3.0        # filtro anti-ruido de madrugada (trampa de las 3 AM en P1)
UMBRAL_RATIO_ALERTA = 1.35      # por encima de 1.2 saludable con margen de confianza
PRIMA_MIN_MXN = 5.0             # umbral de incentivo efectivo definido en P4
PRIMA_MAX_MXN = 40.0            # cota superior dentro del soporte histórico de marzo
FACTOR_RT_MIN = 0.15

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
    """Error cuando faltan las tablas puente o el catálogo del Módulo 1."""


@dataclass(frozen=True)
class ReferenciasModulo1:
    """Tablas puente exportadas por el Módulo 1 e indexadas para consulta rápida."""

    catalogo: pd.DataFrame
    base_operativa: pd.DataFrame
    efecto_bin: pd.DataFrame
    sensibilidad: pd.DataFrame
    respuesta_earnings: pd.DataFrame


def cargar_referencias(modulo1_dir: Path = MODULO1_DIR) -> ReferenciasModulo1:
    """Carga las tablas de processed/ e insights/ generadas por el Módulo 1."""
    insights = modulo1_dir / "data" / "insights"
    requeridos = [
        modulo1_dir / "data" / "processed" / "zones_catalog_enriched.csv",
        insights / "base_operativa_zona_hora.csv",
        insights / "efecto_lluvia_zona_bin.csv",
        insights / "sensibilidad_zona.csv",
        insights / "respuesta_earnings.csv",
    ]
    faltantes = [str(r) for r in requeridos if not r.exists()]
    if faltantes:
        raise ErrorConfiguracionMotor(
            f"Faltan insumos del Módulo 1: {faltantes}. "
            "Ejecuta primero `python modulo1_diagnostico/src/etl.py` y el notebook 02."
        )
    logger.debug("Referencias del Módulo 1 cargadas desde %s", modulo1_dir)
    return ReferenciasModulo1(
        catalogo=pd.read_csv(requeridos[0]).set_index("zone"),
        base_operativa=pd.read_csv(requeridos[1]).set_index(["zone", "hour", "day_type"]),
        efecto_bin=pd.read_csv(requeridos[2]).set_index(["zone", "rain_bin"]),
        sensibilidad=pd.read_csv(requeridos[3]).set_index("zone"),
        respuesta_earnings=pd.read_csv(requeridos[4]).set_index("zone"),
    )


def asignar_rain_bin(precipitacion_mm: float) -> str:
    """Clasifica mm/h usando exactamente los mismos cortes de metricas.py."""
    if precipitacion_mm <= 0:
        return "0"
    etiqueta = pd.cut([precipitacion_mm], bins=CORTES_LLUVIA, labels=ETIQUETAS_LLUVIA)[0]
    return str(etiqueta)


def umbral_lluvia_zona(nivel_sensibilidad: str, hora: int) -> float:
    """Devuelve el umbral mínimo de precipitación (mm/h) según sensibilidad y hora pico/valle."""
    return UMBRALES_LLUVIA_MM[(nivel_sensibilidad, hora in HORAS_PICO)]


def clasificar_riesgo(ratio_proy: float, pedidos_proy: float, hora: int) -> str:
    """Clasifica el riesgo proyectado en BAJO / MEDIO / ALTO / CRÍTICO."""
    if ratio_proy >= 2.40 or (hora in HORAS_PICO and ratio_proy >= 2.10 and pedidos_proy >= 15.0):
        return "CRÍTICO"
    if ratio_proy >= UMBRAL_SATURACION:
        return "ALTO"
    if ratio_proy >= UMBRAL_RATIO_ALERTA:
        return "MEDIO"
    return "BAJO"


def calcular_earnings_recomendado(
    earnings_ref: float,
    ratio_base: float,
    d_pedidos: float,
    d_repartidores: float,
    pendiente_rt_por_mxn: float,
) -> tuple[int, int, float]:
    """Calcula (X_actual, Y_recomendado, prima_mxn) para llevar el ratio proyectado a 1.2."""
    d_rt_necesario = (ratio_base * (1.0 + d_pedidos)) / SALUDABLE_MAX - 1.0
    prima_bruta = (d_rt_necesario - d_repartidores) / pendiente_rt_por_mxn
    prima_acotada = min(PRIMA_MAX_MXN, max(PRIMA_MIN_MXN, prima_bruta))
    x_actual = int(round(earnings_ref))
    y_recomendado = max(x_actual + int(PRIMA_MIN_MXN), int(round(earnings_ref + prima_acotada)))
    return x_actual, y_recomendado, round(float(prima_acotada), 2)


def proyectar_hora(fila: pd.Series, refs: ReferenciasModulo1, horizonte_h: int) -> dict:
    """Proyecta ratio, pedidos en riesgo, déficit RT y ajuste de earnings para una zona-hora."""
    zona = fila["zone"]
    hora = int(fila["hour"])
    day_type = fila["day_type"]
    lluvia_mm = float(fila["precipitation_mm"])

    base = refs.base_operativa.loc[(zona, hora, day_type)]
    sens = refs.sensibilidad.loc[zona]
    resp = refs.respuesta_earnings.loc[zona]

    nivel_sens = str(sens["nivel_sensibilidad"])
    umbral_mm = umbral_lluvia_zona(nivel_sens, hora)
    rain_bin = asignar_rain_bin(lluvia_mm)

    if lluvia_mm <= 0:
        d_pedidos, d_repartidores = 0.0, 0.0
    else:
        ef = refs.efecto_bin.loc[(zona, rain_bin)]
        d_pedidos = float(ef["d_pedidos"])
        d_repartidores = float(ef["d_repartidores"])

    pedidos_base = float(base["pedidos_base"])
    rt_base = float(base["repartidores_base"])
    ratio_base = float(base["ratio_base"])
    earnings_ref = float(base["earnings_ref"])

    pedidos_proy = pedidos_base * (1.0 + d_pedidos)
    rt_proy = rt_base * max(FACTOR_RT_MIN, 1.0 + d_repartidores)
    ratio_proy = (pedidos_proy / rt_proy) if pedidos_base > 0 and rt_proy > 0 else 0.0

    dispara = (
        lluvia_mm >= umbral_mm
        and pedidos_proy >= MIN_PEDIDOS_ALERTA
        and ratio_proy >= UMBRAL_RATIO_ALERTA
    )
    riesgo = clasificar_riesgo(ratio_proy, pedidos_proy, hora)

    if dispara:
        x_mxn, y_mxn, prima = calcular_earnings_recomendado(
            earnings_ref=earnings_ref,
            ratio_base=ratio_base,
            d_pedidos=d_pedidos,
            d_repartidores=d_repartidores,
            pendiente_rt_por_mxn=float(resp["pendiente_rt_por_mxn"]),
        )
    else:
        x_mxn = int(round(earnings_ref))
        y_mxn = x_mxn
        prima = 0.0

    return {
        "zona": zona,
        "timestamp": pd.Timestamp(fila["timestamp"]),
        "hora": hora,
        "day_type": day_type,
        "horizonte_h": horizonte_h,
        "precipitation_mm": round(lluvia_mm, 2),
        "rain_bin": rain_bin,
        "umbral_mm": umbral_mm,
        "nivel_sensibilidad": nivel_sens,
        "ratio_base": round(ratio_base, 2),
        "ratio_proyectado": round(ratio_proy, 2),
        "pedidos_proyectados": round(pedidos_proy, 1),
        "rt_proyectados": round(rt_proy, 1),
        "pedidos_en_riesgo_proy": round(max(0.0, pedidos_proy - SALUDABLE_MAX * rt_proy), 1),
        "deficit_rt_proy": round(max(0.0, pedidos_proy / SALUDABLE_MAX - rt_proy), 1),
        "earnings_actual_mxn": x_mxn,
        "earnings_recomendado_mxn": y_mxn,
        "prima_mxn": prima,
        "riesgo": riesgo,
        "dispara": dispara,
        "d_ratio_historico": round(float(sens["d_ratio"]), 2),
        "d_pedidos_pct": round(d_pedidos * 100, 1),
        "d_repartidores_pct": round(d_repartidores * 100, 1),
        "pct_saturadas_historico": round(float(sens["pct_saturadas_lluvia"]) * 100, 1),
    }


def seleccionar_zonas_secundarias(
    zona: str,
    proyecciones_por_zona: dict[str, dict],
    refs: ReferenciasModulo1,
    max_zonas: int = 2,
) -> list[str]:
    """Prioriza zonas vecinas (y completa con las más vulnerables si hay < 2 vecinas directas)."""
    vecinas_raw = str(refs.catalogo.loc[zona, "neighbor_zones"])
    vecinas = [v.strip() for v in vecinas_raw.split("|") if v.strip() and v.strip() != zona]

    def clave_orden(z: str) -> tuple[float, float]:
        ratio_actual = proyecciones_por_zona.get(z, {}).get("ratio_proyectado", 0.0)
        sens_hist = float(refs.sensibilidad.loc[z, "d_ratio"])
        return (ratio_actual, sens_hist)

    ordenadas = sorted(vecinas, key=clave_orden, reverse=True)
    if len(ordenadas) < max_zonas:
        ranking_global = [
            z for z in refs.sensibilidad.sort_values("d_ratio", ascending=False).index
            if z != zona and z not in ordenadas
        ]
        ordenadas.extend(ranking_global[: max_zonas - len(ordenadas)])
    return ordenadas[:max_zonas]


def evaluar_pronostico(
    pronostico: pd.DataFrame,
    momento_ref: pd.Timestamp,
    refs: ReferenciasModulo1 | None = None,
) -> list[dict]:
    """Evalúa las próximas 3 horas por zona y genera alertas accionables ordenadas por severidad."""
    refs = refs if refs is not None else cargar_referencias()
    ref_hora = pd.Timestamp(momento_ref).floor("h")

    df = pronostico.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["horizonte_h"] = ((df["timestamp"] - ref_hora).dt.total_seconds() // 3600).astype(int)
    ventana = df[df["horizonte_h"].isin([1, 2, 3])].sort_values(["zone", "horizonte_h"])

    proyecciones_zona: dict[str, list[dict]] = {}
    peor_por_zona: dict[str, dict] = {}
    for row in ventana.to_dict(orient="records"):
        proy = proyectar_hora(pd.Series(row), refs, int(row["horizonte_h"]))
        proyecciones_zona.setdefault(proy["zona"], []).append(proy)
        prev = peor_por_zona.get(proy["zona"])
        if prev is None or proy["ratio_proyectado"] > prev["ratio_proyectado"]:
            peor_por_zona[proy["zona"]] = proy

    alertas: list[dict] = []
    for zona, lista_proy in proyecciones_zona.items():
        inmediatas = [p for p in lista_proy if p["horizonte_h"] in (1, 2) and p["dispara"]]
        t3 = [p for p in lista_proy if p["horizonte_h"] == 3 and p["dispara"]]

        if inmediatas:
            objetivo = max(inmediatas, key=lambda p: (p["ratio_proyectado"], p["precipitation_mm"]))
            lluvia_max = max(p["precipitation_mm"] for p in lista_proy if p["horizonte_h"] in (1, 2))
            tipo_alerta = "ACCION_INMEDIATA"
            solo_h1 = len(inmediatas) == 1 and inmediatas[0]["horizonte_h"] == 1
            ventana_txt = "en la próxima hora" if solo_h1 else "en las próximas 2 horas"
            ventana_accion = "en los próximos 30 min"
            accion = (
                f"subir earnings de {objetivo['earnings_actual_mxn']} a "
                f"{objetivo['earnings_recomendado_mxn']} MXN {ventana_accion}"
            )
        elif t3:
            objetivo = t3[0]
            lluvia_max = objetivo["precipitation_mm"]
            tipo_alerta = "PRE_ALERTA_MONITOREO"
            ventana_txt = "en 3 horas"
            ventana_accion = f"confirmar en 60 min (para las {objetivo['hora']:02d}:00 h)"
            accion = (
                f"pre-alerta (3h): mantener {objetivo['earnings_actual_mxn']} MXN por ahora y "
                f"preparar ajuste a {objetivo['earnings_recomendado_mxn']} MXN para las "
                f"{objetivo['hora']:02d}:00 h si persiste el pronóstico"
            )
        else:
            continue

        secundarias = seleccionar_zonas_secundarias(zona, peor_por_zona, refs, max_zonas=2)
        alertas.append({
            "zona": zona,
            "nivel_sensibilidad": objetivo["nivel_sensibilidad"],
            "tipo_alerta": tipo_alerta,
            "hora_objetivo": objetivo["timestamp"].strftime("%Y-%m-%d %H:%M"),
            "horizonte_horas": objetivo["horizonte_h"],
            "ventana_texto": ventana_txt,
            "precipitacion_esperada_mm": round(lluvia_max, 1),
            "rain_bin": objetivo["rain_bin"],
            "riesgo": objetivo["riesgo"],
            "ratio_base": objetivo["ratio_base"],
            "ratio_proyectado": objetivo["ratio_proyectado"],
            "pedidos_proyectados": objetivo["pedidos_proyectados"],
            "pedidos_en_riesgo_proy": objetivo["pedidos_en_riesgo_proy"],
            "deficit_rt_proy": objetivo["deficit_rt_proy"],
            "earnings_actual_mxn": objetivo["earnings_actual_mxn"],
            "earnings_recomendado_mxn": objetivo["earnings_recomendado_mxn"],
            "prima_mxn": objetivo["prima_mxn"],
            "accion_recomendada": accion,
            "ventana_accion": ventana_accion,
            "zonas_secundarias": secundarias,
            "es_escalamiento": False,
            "evidencia_historica": {
                "d_ratio_historico": objetivo["d_ratio_historico"],
                "d_pedidos_pct": objetivo["d_pedidos_pct"],
                "d_repartidores_pct": objetivo["d_repartidores_pct"],
                "pct_saturadas_historico": objetivo["pct_saturadas_historico"],
            },
        })

    alertas.sort(
        key=lambda a: (
            0 if a["tipo_alerta"] == "ACCION_INMEDIATA" else 1,
            -ORDEN_RIESGO[a["riesgo"]],
            -a["ratio_proyectado"],
        )
    )
    return alertas
