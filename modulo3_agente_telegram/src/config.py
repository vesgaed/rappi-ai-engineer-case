"""Configuración del agente: lee `repository/.env` y el entorno.

Dos proveedores de LLM:
- anthropic: API de Anthropic (por defecto si hay ANTHROPIC_API_KEY).
- ollama: modelo local o en el contenedor de Docker (LLM_PROVIDER=ollama).
Sin ninguno, el agente redacta con la plantilla y sigue funcionando.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

REPO_DIR = Path(__file__).resolve().parents[2]
RUTA_ENV_DEFAULT = REPO_DIR / ".env"

MODELOS_DEFAULT = {"anthropic": "claude-haiku-5-5", "ollama": "qwen2.5:3b"}
OLLAMA_HOST_DEFAULT = "http://127.0.0.1:11434"


@dataclass(frozen=True)
class ConfigAgente:
    llm_provider: str          # "anthropic" | "ollama" | ""
    llm_api_key: str
    llm_model: str
    telegram_bot_token: str
    telegram_chat_id: str
    ventana_memoria_horas: float = 3.0
    max_alertas_individuales: int = 3
    ollama_host: str = OLLAMA_HOST_DEFAULT

    @property
    def tiene_llm(self) -> bool:
        if self.llm_provider == "ollama":
            return bool(self.llm_model)
        return self.llm_provider == "anthropic" and bool(self.llm_api_key)

    @property
    def tiene_telegram(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)


def parsear_env_texto(contenido: str) -> dict[str, str]:
    """Convierte el texto de un `.env` en un diccionario (ignora comentarios y líneas vacías)."""
    valores: dict[str, str] = {}
    for linea in contenido.splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        if clave.strip():
            valores[clave.strip()] = valor.strip().strip('"').strip("'")
    return valores


def construir_configuracion(valores: Mapping[str, str]) -> ConfigAgente:
    api_key = valores.get("ANTHROPIC_API_KEY", "").strip()
    proveedor = valores.get("LLM_PROVIDER", "").strip().lower()
    if not proveedor and api_key:
        proveedor = "anthropic"
    if proveedor not in ("", "anthropic", "ollama"):
        raise ValueError(f"LLM_PROVIDER='{proveedor}' no soportado: usa anthropic u ollama")

    return ConfigAgente(
        llm_provider=proveedor,
        llm_api_key=api_key if proveedor == "anthropic" else "",
        llm_model=valores.get("LLM_MODEL", "").strip() or MODELOS_DEFAULT.get(proveedor, ""),
        telegram_bot_token=valores.get("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=valores.get("TELEGRAM_CHAT_ID", "").strip(),
        ventana_memoria_horas=float(valores.get("ALERT_COOLDOWN_HOURS") or 3),
        max_alertas_individuales=int(valores.get("MAX_INDIVIDUAL_ALERTS") or 3),
        ollama_host=(valores.get("OLLAMA_HOST", "").strip() or OLLAMA_HOST_DEFAULT).rstrip("/"),
    )


def cargar_configuracion(ruta_env: Path | None = None, environ: Mapping[str, str] | None = None) -> ConfigAgente:
    """Combina entorno y `.env`. El `.env` del proyecto gana.

    Así una key vieja definida en el sistema operativo no tapa la que se puso en `.env`.
    """
    ruta_env = ruta_env or RUTA_ENV_DEFAULT
    combinado = {k: v for k, v in (environ if environ is not None else os.environ).items() if v}
    if ruta_env.exists():
        combinado.update({k: v for k, v in parsear_env_texto(ruta_env.read_text(encoding="utf-8")).items() if v})
    return construir_configuracion(combinado)
