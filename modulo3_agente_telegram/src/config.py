"""Configuración inmutable y auto-detección limpia de credenciales para el Módulo 3."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

REPO_DIR = Path(__file__).resolve().parents[2]
RUTA_ENV_DEFAULT = REPO_DIR / ".env"

MODELOS_DEFAULT = {
    "ollama": "qwen2.5:3b",
    "lmstudio": "local-model",
    "gemini": "gemini-2.0-flash",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-opus-5-5",
    "groq": "llama-3.3-70b-versatile",
}
PROVEEDORES_LOCALES = frozenset({"ollama", "lmstudio"})
URLS_LOCALES_DEFAULT = {
    "ollama": "http://127.0.0.1:11434/v1/chat/completions",
    "lmstudio": "http://127.0.0.1:1234/v1/chat/completions",
}


@dataclass(frozen=True)
class ConfigAgente:
    llm_provider: str
    llm_api_key: str
    llm_model: str
    telegram_bot_token: str
    telegram_chat_id: str
    ventana_memoria_horas: float = 3.0
    max_alertas_individuales: int = 3
    llm_base_url: str = ""

    @property
    def es_llm_local(self) -> bool:
        return self.llm_provider in PROVEEDORES_LOCALES

    @property
    def tiene_llm(self) -> bool:
        if self.es_llm_local:
            return bool(self.llm_model)
        return bool(self.llm_provider and self.llm_api_key)

    @property
    def tiene_telegram(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)


def parsear_env_texto(contenido: str) -> dict[str, str]:
    """Función pura: convierte contenido de un archivo .env en diccionario clave-valor."""
    valores: dict[str, str] = {}
    for linea_raw in contenido.splitlines():
        linea = linea_raw.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        clave = clave.strip()
        valor = valor.strip().strip('"').strip("'")
        if clave:
            valores[clave] = valor
    return valores


def _inferir_proveedor_desde_key(api_key: str) -> str:
    if api_key.startswith("AIza"):
        return "gemini"
    if api_key.startswith("sk-ant-"):
        return "anthropic"
    if api_key.startswith("gsk_"):
        return "groq"
    if api_key.startswith("sk-"):
        return "openai"
    return "openai" if api_key else ""


def construir_configuracion(valores: Mapping[str, str]) -> ConfigAgente:
    """Función pura: resuelve proveedor, modelo, keys, endpoint local y parámetros."""
    proveedor = valores.get("LLM_PROVIDER", "").strip().lower()
    if proveedor == "local":
        proveedor = "ollama"
    api_key = valores.get("LLM_API_KEY", "").strip()
    base_url = valores.get("LLM_BASE_URL", "").strip()

    if not api_key and not proveedor:
        for prov, var in (
            ("anthropic", "ANTHROPIC_API_KEY"),
            ("gemini", "GEMINI_API_KEY"),
            ("openai", "OPENAI_API_KEY"),
            ("groq", "GROQ_API_KEY"),
        ):
            candidata = valores.get(var, "").strip()
            if candidata:
                api_key = candidata
                proveedor = prov
                break

    if not proveedor and (valores.get("OLLAMA_MODEL", "").strip() or valores.get("OLLAMA_HOST", "").strip()):
        proveedor = "ollama"

    if api_key and not proveedor:
        proveedor = _inferir_proveedor_desde_key(api_key)

    if proveedor == "ollama" and not base_url and valores.get("OLLAMA_HOST", "").strip():
        base_url = valores["OLLAMA_HOST"].strip().rstrip("/") + "/v1/chat/completions"

    if proveedor in PROVEEDORES_LOCALES and not base_url:
        base_url = URLS_LOCALES_DEFAULT[proveedor]

    modelo = (
        valores.get("LLM_MODEL", "").strip()
        or (valores.get("OLLAMA_MODEL", "").strip() if proveedor == "ollama" else "")
        or MODELOS_DEFAULT.get(proveedor, "")
    )
    ventana = float(valores.get("ALERT_COOLDOWN_HOURS", "3.0") or "3.0")
    max_ind = int(valores.get("MAX_INDIVIDUAL_ALERTS", "3") or "3")

    return ConfigAgente(
        llm_provider=proveedor,
        llm_api_key=api_key,
        llm_model=modelo,
        telegram_bot_token=valores.get("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=valores.get("TELEGRAM_CHAT_ID", "").strip(),
        ventana_memoria_horas=ventana,
        max_alertas_individuales=max_ind,
        llm_base_url=base_url,
    )


def cargar_configuracion(
    ruta_env: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> ConfigAgente:
    """Lee variables del entorno y del `.env`; el `.env` del proyecto tiene prioridad.

    Así una key vieja definida en el sistema operativo no tapa la que se puso en `.env`.
    """
    ruta_env = ruta_env or RUTA_ENV_DEFAULT
    env_actual = environ if environ is not None else os.environ
    combinado: dict[str, str] = {k: v for k, v in env_actual.items() if v}
    if ruta_env.exists():
        desde_archivo = parsear_env_texto(ruta_env.read_text(encoding="utf-8"))
        combinado.update({k: v for k, v in desde_archivo.items() if v})
    return construir_configuracion(combinado)
