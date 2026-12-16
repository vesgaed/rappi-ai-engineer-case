"""Deduplicación de alertas con núcleo funcional puro y borde I/O auditable."""

from __future__ import annotations

import json
import logging
from dataclasses import replace
from pathlib import Path
from typing import Mapping, Sequence

import pandas as pd

from modelos import AlertaOperacional, EstadoMemoriaZona, ResultadoDeduplicacion
from reglas import ORDEN_RIESGO

REPO_DIR = Path(__file__).resolve().parents[2]
RUTA_ESTADO_DEFAULT = Path(__file__).resolve().parents[1] / "data" / "estado_alertas.json"
RUTA_LOG_DEFAULT = REPO_DIR / "logs" / "motor_alertas.jsonl"

UMBRAL_ESCALAMIENTO_MXN = 8

logger = logging.getLogger("rappi.modulo2.dedup")


def _debe_escalar(nueva: AlertaOperacional, previa: EstadoMemoriaZona) -> bool:
    """Función pura: determina si el evento empeoró lo suficiente para re-alertar."""
    subio_riesgo = ORDEN_RIESGO[nueva.riesgo] > ORDEN_RIESGO.get(previa.riesgo, 0)
    paso_a_inmediata = (
        previa.tipo_alerta == "PRE_ALERTA_MONITOREO"
        and nueva.tipo_alerta == "ACCION_INMEDIATA"
    )
    subio_pago = (nueva.earnings_recomendado_mxn - previa.earnings_recomendado_mxn) >= UMBRAL_ESCALAMIENTO_MXN
    return subio_riesgo or paso_a_inmediata or subio_pago


def evaluar_deduplicacion(
    alertas: Sequence[AlertaOperacional | Mapping],
    estado_actual: Mapping[str, EstadoMemoriaZona | Mapping],
    momento_ref: pd.Timestamp,
    ventana_horas: float = 3.0,
) -> ResultadoDeduplicacion:
    """Núcleo funcional puro: no muta entradas ni realiza I/O."""
    ref_ts = pd.Timestamp(momento_ref)

    estado_vigente: dict[str, EstadoMemoriaZona] = {}
    for zona, reg_raw in estado_actual.items():
        reg = reg_raw if isinstance(reg_raw, EstadoMemoriaZona) else EstadoMemoriaZona.from_dict(reg_raw)
        # La ventana cuenta desde la última vez que se detectó el evento, no desde el primer aviso:
        # mientras la lluvia sigue, es el mismo evento y no se repite la alerta.
        ultima_ts = pd.Timestamp(reg.ultima_deteccion or reg.emitida_en)
        horas_transcurridas = (ref_ts - ultima_ts).total_seconds() / 3600.0
        if 0.0 <= horas_transcurridas < ventana_horas:
            estado_vigente[zona] = reg

    emitidas: list[AlertaOperacional] = []
    suprimidas: list[tuple[AlertaOperacional, str]] = []
    nuevo_estado = dict(estado_vigente)

    for alerta_raw in alertas:
        alerta = alerta_raw if isinstance(alerta_raw, AlertaOperacional) else AlertaOperacional.from_dict(alerta_raw)
        previa = nuevo_estado.get(alerta.zona)

        if previa is not None and not _debe_escalar(alerta, previa):
            suprimidas.append((alerta, f"mismo_evento_ventana_{ventana_horas:g}h"))
            nuevo_estado[alerta.zona] = replace(previa, ultima_deteccion=ref_ts.strftime("%Y-%m-%d %H:%M:%S"))
            continue

        emitida = alerta.with_escalamiento(previa is not None)
        emitidas.append(emitida)
        nuevo_estado[alerta.zona] = EstadoMemoriaZona(
            emitida_en=ref_ts.strftime("%Y-%m-%d %H:%M:%S"),
            riesgo=emitida.riesgo,
            tipo_alerta=emitida.tipo_alerta,
            earnings_recomendado_mxn=emitida.earnings_recomendado_mxn,
            precipitacion_esperada_mm=emitida.precipitacion_esperada_mm,
            ultima_deteccion=ref_ts.strftime("%Y-%m-%d %H:%M:%S"),
        )

    return ResultadoDeduplicacion(
        emitidas=tuple(emitidas),
        suprimidas=tuple(suprimidas),
        nuevo_estado=nuevo_estado,
    )


def _cargar_estado(ruta_estado: Path) -> dict[str, dict]:
    if not ruta_estado.exists():
        return {}
    try:
        return json.loads(ruta_estado.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("No se pudo leer estado previo (%s); se inicia limpio: %s", ruta_estado, exc)
        return {}


def _guardar_estado(estado: Mapping[str, EstadoMemoriaZona], ruta_estado: Path) -> None:
    ruta_estado.parent.mkdir(parents=True, exist_ok=True)
    serializable = {zona: reg.to_dict() for zona, reg in estado.items()}
    ruta_estado.write_text(json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8")


def _registrar_log(
    ruta_log: Path,
    momento_ref: pd.Timestamp,
    fuente_clima: str,
    zonas_evaluadas: int,
    emitidas: Sequence[dict],
    suprimidas: Sequence[dict],
) -> None:
    ruta_log.parent.mkdir(parents=True, exist_ok=True)
    entrada = {
        "timestamp_ejecucion": pd.Timestamp(momento_ref).strftime("%Y-%m-%d %H:%M:%S"),
        "fuente_clima": fuente_clima,
        "zonas_evaluadas": zonas_evaluadas,
        "total_emitidas": len(emitidas),
        "total_suprimidas": len(suprimidas),
        "emitidas": [
            {
                "zona": a["zona"],
                "riesgo": a["riesgo"],
                "tipo_alerta": a["tipo_alerta"],
                "lluvia_mm": a["precipitacion_esperada_mm"],
                "ratio_proyectado": a["ratio_proyectado"],
                "earnings": f"{a['earnings_actual_mxn']}->{a['earnings_recomendado_mxn']}",
                "es_escalamiento": a["es_escalamiento"],
            }
            for a in emitidas
        ],
        "suprimidas": [
            {"zona": a["zona"], "riesgo": a["riesgo"], "motivo": a.get("motivo_supresion", "")}
            for a in suprimidas
        ],
    }
    with ruta_log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entrada, ensure_ascii=False) + "\n")


def filtrar_y_registrar_alertas(
    alertas: list[dict],
    momento_ref: pd.Timestamp,
    fuente_clima: str = "open-meteo",
    zonas_evaluadas: int = 14,
    ventana_horas: float = 3.0,
    usar_dedup: bool = True,
    limpiar_estado: bool = False,
    ruta_estado: Path | None = None,
    ruta_log: Path | None = None,
) -> tuple[list[dict], list[dict]]:
    """Borde imperativo: carga estado, invoca núcleo puro, persiste estado y audita en JSONL."""
    ruta_estado = ruta_estado or RUTA_ESTADO_DEFAULT
    ruta_log = ruta_log or RUTA_LOG_DEFAULT
    ref_ts = pd.Timestamp(momento_ref)

    if limpiar_estado and ruta_estado.exists():
        ruta_estado.unlink()

    if not usar_dedup:
        emitidas = [dict(a) for a in alertas]
        _registrar_log(ruta_log, ref_ts, fuente_clima, zonas_evaluadas, emitidas, [])
        return emitidas, []

    estado_previo = _cargar_estado(ruta_estado)
    resultado = evaluar_deduplicacion(
        alertas=alertas,
        estado_actual=estado_previo,
        momento_ref=ref_ts,
        ventana_horas=ventana_horas,
    )

    emitidas_dict = [a.to_dict() for a in resultado.emitidas]
    suprimidas_dict = [dict(a.to_dict(), motivo_supresion=motivo) for a, motivo in resultado.suprimidas]

    _guardar_estado(resultado.nuevo_estado, ruta_estado)
    _registrar_log(ruta_log, ref_ts, fuente_clima, zonas_evaluadas, emitidas_dict, suprimidas_dict)
    logger.info("Deduplicación completada: emitidas=%d, suprimidas=%d", len(emitidas_dict), len(suprimidas_dict))
    return emitidas_dict, suprimidas_dict
