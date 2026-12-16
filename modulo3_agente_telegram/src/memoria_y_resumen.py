"""Memoria de envíos, agrupación anti-fatiga y resumen diario (bonus del Módulo 3).

La regla de "no repetir la alerta" vive en un solo lugar: `evaluar_deduplicacion` del Módulo 2.
Aquí solo se carga y guarda su estado, con un archivo para operación real y otro para simulación.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Mapping, Sequence

import pandas as pd

REPO_DIR = Path(__file__).resolve().parents[2]
for _ruta in (REPO_DIR / "modulo2_motor_alertas" / "src", REPO_DIR / "modulo1_diagnostico" / "src"):
    if str(_ruta) not in sys.path:
        sys.path.insert(0, str(_ruta))

from clima import obtener_pronostico_historico  # noqa: E402
from deduplicacion import evaluar_deduplicacion  # noqa: E402
from reglas import PRIMA_MIN_MXN, cargar_referencias, evaluar_pronostico  # noqa: E402
import metricas  # noqa: E402

DIR_DATOS = Path(__file__).resolve().parents[1] / "data"
RUTA_MEMORIA_VIVO = DIR_DATOS / "memoria_vivo.json"
RUTA_MEMORIA_SIMULACION = DIR_DATOS / "memoria_simulacion.json"
RUTA_OPS_HISTORICO = REPO_DIR / "modulo1_diagnostico" / "data" / "processed" / "operations_hourly_enriched.csv"

logger = logging.getLogger("rappi.modulo3.memoria")


def ruta_memoria(es_simulacion: bool) -> Path:
    return RUTA_MEMORIA_SIMULACION if es_simulacion else RUTA_MEMORIA_VIVO


def cargar_memoria(ruta: Path) -> dict[str, dict]:
    if not ruta.exists():
        return {}
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Memoria ilegible (%s), se inicia vacía: %s", ruta, exc)
        return {}


def guardar_memoria(estado: Mapping[str, object], ruta: Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    serializable = {z: (r.to_dict() if hasattr(r, "to_dict") else dict(r)) for z, r in estado.items()}
    ruta.write_text(json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8")


def agrupar_alertas_antifatiga(alertas: Sequence[Mapping], max_individuales: int = 3) -> tuple[list[dict], list[dict]]:
    """Las N más urgentes van en mensaje propio; el resto en un solo consolidado."""
    copias = [dict(a) for a in alertas]
    return copias[:max_individuales], copias[max_individuales:]


# --------------------------------------------------------------------------- resumen diario


def _dia_con_bono(ops: pd.DataFrame, fecha: str) -> bool:
    """Mismo criterio que el backtest: algún evento de lluvia del día con prima media >= 5 MXN."""
    ops = ops.pipe(metricas.agregar_metricas).pipe(metricas.agregar_base_comparable).pipe(metricas.identificar_eventos_lluvia)
    eventos = ops[(ops["date"] == fecha)].dropna(subset=["evento_id"])
    return bool((eventos.groupby("evento_id")["prima_unitaria"].mean() >= PRIMA_MIN_MXN).any())


def _ventana_cubre(alerta: Mapping, momento_ref: pd.Timestamp, hora: pd.Timestamp) -> bool:
    return momento_ref.floor("h") <= hora <= momento_ref.floor("h") + pd.Timedelta(hours=3)


def generar_resumen_real_vs_proyectado(fecha: str, ruta_ops: Path = RUTA_OPS_HISTORICO, ventana_horas: float = 3.0) -> str:
    """Corre el motor hora por hora sobre un día del dataset y compara lo anunciado con lo que pasó.

    Usa la lluvia observada como si fuera el pronóstico (pronóstico perfecto), así que mide el modelo
    operacional, no el error del pronóstico del clima.
    """
    ops = pd.read_csv(ruta_ops)
    dia = ops[ops["date"] == fecha].copy()
    if dia.empty:
        raise ValueError(f"No hay datos para {fecha}")
    dia["timestamp"] = pd.to_datetime(dia["date"]) + pd.to_timedelta(dia["hour"], unit="h")
    real = dia.set_index(["zone", "timestamp"])["ratio"]

    refs = cargar_referencias()
    memoria: dict = {}
    enviadas: list[tuple[pd.Timestamp, dict]] = []
    for hora in range(24):
        momento = pd.Timestamp(f"{fecha} {hora:02d}:00")
        pronostico, momento = obtener_pronostico_historico(momento, ruta_ops=ruta_ops)
        candidatas = evaluar_pronostico(pronostico, momento, refs=refs)
        res = evaluar_deduplicacion(candidatas, memoria, momento, ventana_horas=ventana_horas)
        memoria = res.nuevo_estado
        enviadas.extend((momento, a.to_dict()) for a in res.emitidas)

    errores, falsas = [], 0
    for momento, a in enviadas:
        objetivo = pd.Timestamp(a["hora_objetivo"])
        if (a["zona"], objetivo) in real.index:
            errores.append(a["ratio_proyectado"] - float(real[(a["zona"], objetivo)]))
        horas = pd.date_range(momento.floor("h"), momento.floor("h") + pd.Timedelta(hours=3), freq="h")
        maximo = max((float(real.get((a["zona"], h), 0)) for h in horas), default=0)
        falsas += maximo <= 1.2

    saturadas = dia[dia["ratio"] > 1.8]
    anticipadas = sum(
        any(a["zona"] == s.zone and _ventana_cubre(a, m, s.timestamp) for m, a in enviadas)
        for s in saturadas.itertuples()
    )
    niveles = pd.Series([a["riesgo"] for _, a in enviadas]).value_counts()
    con_bono = _dia_con_bono(ops, fecha)

    lineas = [
        f"📊 Resumen del día {fecha} · real vs proyectado",
        f"🌧️ {int(dia.loc[dia['precipitation_mm'] >= 0.5, 'hour'].nunique())} h con lluvia ≥ 0.5 mm/h "
        f"(máx {dia['precipitation_mm'].max():.1f} mm/h)",
        f"🚨 Alertas enviadas: {len(enviadas)} en {len({a['zona'] for _, a in enviadas})} zonas ("
        + ", ".join(f"{n} {r}" for r, n in niveles.items()) + ")" if enviadas else "🚨 Alertas enviadas: 0",
        f"🎯 Saturación real (> 1.8): {len(saturadas)} horas-zona · {anticipadas} anticipadas · "
        f"{len(saturadas) - anticipadas} sin alerta previa",
        f"⚠️ Alertas sin problema real (ratio ≤ 1.2 en su ventana): {falsas}",
    ]
    if errores:
        lineas.append(f"📐 Ratio proyectado − real en la hora objetivo: error medio {pd.Series(errores).abs().mean():.2f}, "
                      f"sesgo {pd.Series(errores).mean():+.2f}")
    lineas.append("Nota: la lluvia observada se usó como pronóstico perfecto."
                  + (" Ese día hubo bono de lluvia: lo real incluye su efecto." if con_bono else ""))
    return "\n".join(lineas)


def generar_resumen_desde_logs(fecha: str, ruta_log: Path = REPO_DIR / "logs" / "agente_telegram.jsonl") -> str:
    """Para días fuera del dataset (operación real) solo hay lo proyectado: se resume el log."""
    registros = []
    if ruta_log.exists():
        registros = [json.loads(l) for l in ruta_log.read_text(encoding="utf-8").splitlines() if l.strip()]
    del_dia = [r for r in registros if str(r.get("timestamp_referencia", "")).startswith(fecha)]
    notifs = [n for r in del_dia for n in r.get("notificaciones", [])]
    zonas = sorted({z for n in notifs for z in n.get("alerta_zonas", [])})
    return "\n".join([
        f"📊 Resumen del agente {fecha}",
        f"• Corridas: {len(del_dia)} · mensajes: {len(notifs)} · enviados a Telegram: "
        f"{sum(1 for n in notifs if n.get('telegram', {}).get('enviado'))}",
        f"• Zonas alertadas: {', '.join(zonas) if zonas else 'ninguna'}",
        f"• Costo LLM del día: ${sum(float(r.get('costo_total_usd', 0)) for r in del_dia):.4f} USD",
        "• Sin datos operativos reales de hoy: el contraste real vs proyectado se hace con el histórico.",
    ])
