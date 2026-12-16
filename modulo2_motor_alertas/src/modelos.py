"""Modelos de datos inmutables del Motor de Alertas (Módulo 2)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Mapping


@dataclass(frozen=True)
class EvidenciaHistorica:
    d_ratio_historico: float
    d_pedidos_pct: float
    d_repartidores_pct: float
    pct_saturadas_historico: float

    @classmethod
    def from_dict(cls, data: Mapping) -> EvidenciaHistorica:
        return cls(
            d_ratio_historico=float(data.get("d_ratio_historico", 0.0)),
            d_pedidos_pct=float(data.get("d_pedidos_pct", 0.0)),
            d_repartidores_pct=float(data.get("d_repartidores_pct", 0.0)),
            pct_saturadas_historico=float(data.get("pct_saturadas_historico", 0.0)),
        )


@dataclass(frozen=True)
class AlertaOperacional:
    zona: str
    riesgo: str
    tipo_alerta: str
    precipitacion_esperada_mm: float
    ratio_proyectado: float
    earnings_actual_mxn: int
    earnings_recomendado_mxn: int
    nivel_sensibilidad: str = "Normal"
    hora_objetivo: str = ""
    horizonte_horas: int = 1
    ventana_texto: str = "en la próxima hora"
    rain_bin: str = "0-0.5"
    ratio_base: float = 1.0
    pedidos_proyectados: float = 0.0
    pedidos_en_riesgo_proy: float = 0.0
    deficit_rt_proy: float = 0.0
    prima_mxn: float = 0.0
    accion_recomendada: str = ""
    ventana_accion: str = "en los próximos 30 min"
    zonas_secundarias: tuple[str, ...] = ()
    es_escalamiento: bool = False
    evidencia_historica: EvidenciaHistorica = EvidenciaHistorica(0.0, 0.0, 0.0, 0.0)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["zonas_secundarias"] = list(self.zonas_secundarias)
        return data

    def with_escalamiento(self, es_escalamiento: bool) -> AlertaOperacional:
        return AlertaOperacional(
            zona=self.zona,
            riesgo=self.riesgo,
            tipo_alerta=self.tipo_alerta,
            precipitacion_esperada_mm=self.precipitacion_esperada_mm,
            ratio_proyectado=self.ratio_proyectado,
            earnings_actual_mxn=self.earnings_actual_mxn,
            earnings_recomendado_mxn=self.earnings_recomendado_mxn,
            nivel_sensibilidad=self.nivel_sensibilidad,
            hora_objetivo=self.hora_objetivo,
            horizonte_horas=self.horizonte_horas,
            ventana_texto=self.ventana_texto,
            rain_bin=self.rain_bin,
            ratio_base=self.ratio_base,
            pedidos_proyectados=self.pedidos_proyectados,
            pedidos_en_riesgo_proy=self.pedidos_en_riesgo_proy,
            deficit_rt_proy=self.deficit_rt_proy,
            prima_mxn=self.prima_mxn,
            accion_recomendada=self.accion_recomendada,
            ventana_accion=self.ventana_accion,
            zonas_secundarias=self.zonas_secundarias,
            es_escalamiento=es_escalamiento,
            evidencia_historica=self.evidencia_historica,
        )

    @classmethod
    def from_dict(cls, data: Mapping) -> AlertaOperacional:
        evidencia_raw = data.get("evidencia_historica") or {}
        secundarias = tuple(data.get("zonas_secundarias") or ())
        return cls(
            zona=str(data["zona"]),
            riesgo=str(data["riesgo"]),
            tipo_alerta=str(data["tipo_alerta"]),
            precipitacion_esperada_mm=float(data["precipitacion_esperada_mm"]),
            ratio_proyectado=float(data["ratio_proyectado"]),
            earnings_actual_mxn=int(data["earnings_actual_mxn"]),
            earnings_recomendado_mxn=int(data["earnings_recomendado_mxn"]),
            nivel_sensibilidad=str(data.get("nivel_sensibilidad", "Normal")),
            hora_objetivo=str(data.get("hora_objetivo", "")),
            horizonte_horas=int(data.get("horizonte_horas", 1)),
            ventana_texto=str(data.get("ventana_texto", "en la próxima hora")),
            rain_bin=str(data.get("rain_bin", "0-0.5")),
            ratio_base=float(data.get("ratio_base", 1.0)),
            pedidos_proyectados=float(data.get("pedidos_proyectados", 0.0)),
            pedidos_en_riesgo_proy=float(data.get("pedidos_en_riesgo_proy", 0.0)),
            deficit_rt_proy=float(data.get("deficit_rt_proy", 0.0)),
            prima_mxn=float(data.get("prima_mxn", 0.0)),
            accion_recomendada=str(data.get("accion_recomendada", "")),
            ventana_accion=str(data.get("ventana_accion", "en los próximos 30 min")),
            zonas_secundarias=secundarias,
            es_escalamiento=bool(data.get("es_escalamiento", False)),
            evidencia_historica=EvidenciaHistorica.from_dict(evidencia_raw),
        )


@dataclass(frozen=True)
class EstadoMemoriaZona:
    emitida_en: str
    riesgo: str
    tipo_alerta: str
    earnings_recomendado_mxn: int
    precipitacion_esperada_mm: float

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping) -> EstadoMemoriaZona:
        return cls(
            emitida_en=str(data["emitida_en"]),
            riesgo=str(data["riesgo"]),
            tipo_alerta=str(data["tipo_alerta"]),
            earnings_recomendado_mxn=int(data["earnings_recomendado_mxn"]),
            precipitacion_esperada_mm=float(data.get("precipitacion_esperada_mm", 0.0)),
        )


@dataclass(frozen=True)
class ResultadoDeduplicacion:
    emitidas: tuple[AlertaOperacional, ...]
    suprimidas: tuple[tuple[AlertaOperacional, str], ...]
    nuevo_estado: dict[str, EstadoMemoriaZona]
