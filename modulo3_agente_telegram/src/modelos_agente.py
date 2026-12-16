"""Modelos inmutables de datos para el Agente AI y Notificaciones Telegram (Módulo 3)."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class MensajePrompt:
    system_prompt: str
    user_prompt: str


@dataclass(frozen=True)
class RespuestaLLM:
    texto: str
    proveedor: str
    modelo: str
    tokens_entrada: int
    tokens_salida: int
    costo_estimado_usd: float
    latencia_ms: int
    modo_redaccion: str  # "llm" | "fallback_determinista"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ResultadoTelegram:
    enviado: bool
    message_id: int | None
    chat_id: str
    modo_envio: str  # "telegram_api" | "dry_run" | "error"
    error: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class NotificacionEmitida:
    alerta_zonas: tuple[str, ...]
    tipo_notificacion: str  # "individual" | "consolidada" | "resumen_diario"
    mensaje: str
    llm: RespuestaLLM
    telegram: ResultadoTelegram
    validacion_ok: bool
    motivos_validacion: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "alerta_zonas": list(self.alerta_zonas),
            "tipo_notificacion": self.tipo_notificacion,
            "mensaje": self.mensaje,
            "llm": self.llm.to_dict(),
            "telegram": self.telegram.to_dict(),
            "validacion_ok": self.validacion_ok,
            "motivos_validacion": list(self.motivos_validacion),
        }
