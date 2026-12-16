"""Memoria del agente, mitigación de alert fatigue y resumen diario automático (Bonus)."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Mapping, Sequence

import pandas as pd

REPO_DIR = Path(__file__).resolve().parents[2]
MODULO2_SRC = REPO_DIR / "modulo2_motor_alertas" / "src"
if str(MODULO2_SRC) not in sys.path:
    sys.path.insert(0, str(MODULO2_SRC))

from modelos import EstadoMemoriaZona  # noqa: E402
from reglas import ORDEN_RIESGO  # noqa: E402

RUTA_MEMORIA_DEFAULT = Path(__file__).resolve().parents[1] / "data" / "memoria_agente.json"
RUTA_OPS_HISTORICO = REPO_DIR / "modulo1_diagnostico" / "data" / "processed" / "operations_hourly_enriched.csv"

UMBRAL_ESCALAMIENTO_MXN = 8

logger = logging.getLogger("rappi.modulo3.memoria")


def filtrar_memoria_envios(
    alertas: Sequence[Mapping],
    estado_memoria: Mapping[str, Mapping | EstadoMemoriaZona],
    momento_ref: pd.Timestamp,
    ventana_horas: float = 3.0,
) -> tuple[list[dict], list[dict]]:
    """Función pura: filtra alertas ya notificadas a Telegram dentro de `ventana_horas`."""
    ref_ts = pd.Timestamp(momento_ref)
    vigentes: dict[str, EstadoMemoriaZona] = {}
    for zona, reg_raw in estado_memoria.items():
        reg = reg_raw if isinstance(reg_raw, EstadoMemoriaZona) else EstadoMemoriaZona.from_dict(reg_raw)
        horas = (ref_ts - pd.Timestamp(reg.emitida_en)).total_seconds() / 3600.0
        if 0.0 <= horas < ventana_horas:
            vigentes[zona] = reg

    enviar: list[dict] = []
    suprimidas: list[dict] = []
    for alerta in alertas:
        copia = dict(alerta)
        previa = vigentes.get(copia["zona"])
        if previa is not None:
            subio_riesgo = ORDEN_RIESGO[copia["riesgo"]] > ORDEN_RIESGO.get(previa.riesgo, 0)
            paso_inmediata = (
                previa.tipo_alerta == "PRE_ALERTA_MONITOREO"
                and copia["tipo_alerta"] == "ACCION_INMEDIATA"
            )
            subio_pago = (int(copia["earnings_recomendado_mxn"]) - previa.earnings_recomendado_mxn) >= UMBRAL_ESCALAMIENTO_MXN
            if not (subio_riesgo or paso_inmediata or subio_pago):
                copia["motivo_supresion"] = f"notificada_en_memoria_{ventana_horas:g}h"
                suprimidas.append(copia)
                continue
            copia["es_escalamiento"] = True
        enviar.append(copia)
    return enviar, suprimidas


def actualizar_memoria_envios(
    estado_actual: Mapping[str, Mapping | EstadoMemoriaZona],
    alertas_enviadas_ok: Sequence[Mapping],
    momento_ref: pd.Timestamp,
    ventana_horas: float = 3.0,
) -> dict[str, dict]:
    """Función pura: devuelve el nuevo estado tras envíos exitosos (sin mutar `estado_actual`)."""
    ref_ts = pd.Timestamp(momento_ref)
    nuevo: dict[str, dict] = {}
    for zona, reg_raw in estado_actual.items():
        reg = reg_raw if isinstance(reg_raw, EstadoMemoriaZona) else EstadoMemoriaZona.from_dict(reg_raw)
        horas = (ref_ts - pd.Timestamp(reg.emitida_en)).total_seconds() / 3600.0
        if 0.0 <= horas < ventana_horas:
            nuevo[zona] = reg.to_dict()

    for a in alertas_enviadas_ok:
        nuevo[str(a["zona"])] = {
            "emitida_en": ref_ts.strftime("%Y-%m-%d %H:%M:%S"),
            "riesgo": str(a["riesgo"]),
            "tipo_alerta": str(a["tipo_alerta"]),
            "earnings_recomendado_mxn": int(a["earnings_recomendado_mxn"]),
            "precipitacion_esperada_mm": float(a["precipitacion_esperada_mm"]),
        }
    return nuevo


def agrupar_alertas_antifatiga(
    alertas: Sequence[Mapping],
    max_individuales: int = 3,
) -> tuple[list[dict], list[dict]]:
    """Función pura: Top-N individuales prioritarias + resto para consolidado anti-fatiga."""
    copias = [dict(a) for a in alertas]
    if len(copias) <= max_individuales:
        return copias, []
    return copias[:max_individuales], copias[max_individuales:]


def cargar_memoria(ruta: Path = RUTA_MEMORIA_DEFAULT) -> dict[str, dict]:
    if not ruta.exists():
        return {}
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Memoria ilegible (%s), se reinicia vacía: %s", ruta, exc)
        return {}


def guardar_memoria(estado: Mapping[str, Mapping], ruta: Path = RUTA_MEMORIA_DEFAULT) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")


def generar_resumen_diario_historico(
    fecha: str,
    ruta_ops: Path = RUTA_OPS_HISTORICO,
) -> str:
    """Genera el resumen diario real vs. esperado para una fecha del dataset (Bonus 3)."""
    ops = pd.read_csv(ruta_ops)
    dia = ops[ops["date"] == fecha]
    if dia.empty:
        raise ValueError(f"No hay datos para la fecha {fecha} en {ruta_ops}")

    lluvia_max = float(dia["precipitation_mm"].max())
    horas_lluvia = int(dia.loc[dia["precipitation_mm"] >= 0.5, "hour"].nunique())
    horas_sat = int(dia["is_saturated"].sum())
    pedidos_tot = int(dia["orders"].sum())
    ratio_dia = float(dia["orders"].sum() / dia["connected_rt"].sum())
    gasto_total = float(dia["total_earnings_mxn"].sum())
    earn_medio = float(dia["earnings"].mean())

    top_zonas = (
        dia.groupby("zone")
        .agg(horas_sat=("is_saturated", "sum"), ratio_max=("ratio", "max"))
        .sort_values(["horas_sat", "ratio_max"], ascending=False)
        .head(3)
    )
    detalle_top = ", ".join(
        f"{z} ({int(r.horas_sat)}h sat, máx {r.ratio_max:.1f})" for z, r in top_zonas.iterrows()
    )

    return "\n".join([
        f"📊 Resumen Diario Operaciones — Monterrey ({fecha})",
        f"• Clima: {horas_lluvia} h con lluvia ≥ 0.5 mm/h (máx {lluvia_max:.1f} mm/hr)",
        f"• Desempeño real: {pedidos_tot:,} pedidos | ratio agregado {ratio_dia:.2f} | {horas_sat} horas-zona saturadas",
        f"• Incentivos: earnings medio {earn_medio:.1f} MXN | gasto total {gasto_total:,.0f} MXN",
        f"• Zonas más tensionadas: {detalle_top}",
    ])


def generar_resumen_diario_logs(
    fecha: str,
    ruta_log_agente: Path = REPO_DIR / "logs" / "agente_telegram.jsonl",
) -> str:
    """Resume las alertas emitidas por el agente en `fecha` desde la bitácora JSONL (Bonus 3)."""
    if not ruta_log_agente.exists():
        return f"📊 Resumen Diario Agente ({fecha}): sin ejecuciones registradas aún."

    registros = [
        json.loads(line)
        for line in ruta_log_agente.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    del_dia = [r for r in registros if str(r.get("timestamp_referencia", "")).startswith(fecha)]
    if not del_dia:
        return f"📊 Resumen Diario Agente ({fecha}): 0 corridas registradas para esa fecha."

    total_notifs = sum(len(r.get("notificaciones", [])) for r in del_dia)
    costo_total = sum(float(r.get("costo_total_usd", 0.0)) for r in del_dia)
    zonas = sorted({z for r in del_dia for n in r.get("notificaciones", []) for z in n.get("alerta_zonas", [])})
    return "\n".join([
        f"📊 Resumen Diario Agente AI — Monterrey ({fecha})",
        f"• Corridas auditadas: {len(del_dia)} | Notificaciones generadas: {total_notifs}",
        f"• Zonas cubiertas: {', '.join(zonas) if zonas else 'Ninguna'}",
        f"• Costo acumulado LLM: ${costo_total:.5f} USD",
    ])
