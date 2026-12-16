"""Adaptador multi-proveedor LLM con cálculo de costo USD, guardrail y fallback determinista."""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from typing import Mapping, Sequence

from config import ConfigAgente
from modelos_agente import MensajePrompt, RespuestaLLM
from prompts import (
    construir_prompt_alerta,
    construir_prompt_tormenta_consolidada,
    renderizar_consolidado_determinista,
    renderizar_mensaje_determinista,
    validar_mensaje_alerta,
)

logger = logging.getLogger("rappi.modulo3.llm")

# Precios aproximados por 1M tokens (USD)
PRECIOS_USD_1M: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-2.5-flash": (0.15, 0.60),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "llama-3.3-70b-versatile": (0.59, 0.79),
}


class ErrorProveedorLLM(RuntimeError):
    """Error al consultar o interpretar la respuesta del proveedor LLM."""


def estimar_costo_usd(modelo: str, tokens_in: int, tokens_out: int, proveedor: str = "") -> float:
    """Función pura: calcula el costo estimado en USD para un llamado LLM."""
    if proveedor in ("ollama", "lmstudio"):
        return 0.0
    in_rate, out_rate = PRECIOS_USD_1M.get(modelo, (0.50, 1.50))
    costo = (tokens_in / 1_000_000) * in_rate + (tokens_out / 1_000_000) * out_rate
    return round(costo, 6)


def construir_peticion_llm(
    prompt: MensajePrompt,
    proveedor: str,
    modelo: str,
    api_key: str,
    base_url: str = "",
) -> tuple[str, dict[str, str], dict]:
    """Función pura: construye (url, headers, payload) según el proveedor LLM."""
    if proveedor == "gemini":
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{modelo}:generateContent?key={api_key}"
        )
        headers = {"Content-Type": "application/json"}
        payload = {
            "systemInstruction": {"parts": [{"text": prompt.system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": prompt.user_prompt}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 260},
        }
        return url, headers, payload

    if proveedor in ("openai", "groq", "ollama", "lmstudio"):
        urls_default = {
            "openai": "https://api.openai.com/v1/chat/completions",
            "groq": "https://api.groq.com/openai/v1/chat/completions",
            "ollama": "http://127.0.0.1:11434/v1/chat/completions",
            "lmstudio": "http://127.0.0.1:1234/v1/chat/completions",
        }
        url = base_url or urls_default[proveedor]
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        elif proveedor in ("ollama", "lmstudio"):
            headers["Authorization"] = "Bearer local"
        payload = {
            "model": modelo,
            "temperature": 0.2,
            "max_tokens": 260,
            "messages": [
                {"role": "system", "content": prompt.system_prompt},
                {"role": "user", "content": prompt.user_prompt},
            ],
        }
        return url, headers, payload

    if proveedor == "anthropic":
        # Messages API. Los modelos Claude 5 siempre razonan antes de responder:
        # effort "low" lo mantiene corto y max_tokens deja margen para ese razonamiento.
        # temperature ya no se acepta en estos modelos. "fallbacks" reintenta en el
        # servidor con otro modelo si el primero declina la petición.
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "anthropic-beta": "server-side-fallback-2026-07-01",
        }
        payload = {
            "model": modelo,
            "max_tokens": 2000,
            "output_config": {"effort": "low"},
            "fallbacks": "default",
            "system": prompt.system_prompt,
            "messages": [{"role": "user", "content": prompt.user_prompt}],
        }
        return url, headers, payload

    raise ErrorProveedorLLM(f"Proveedor LLM no soportado: '{proveedor}'")


def parsear_respuesta_llm(data: Mapping, proveedor: str) -> tuple[str, int, int]:
    """Función pura: extrae (texto, tokens_entrada, tokens_salida) de la respuesta JSON."""
    if proveedor == "gemini":
        candidates = data.get("candidates") or []
        if not candidates:
            raise ErrorProveedorLLM("Respuesta de Gemini sin candidates")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        texto = "".join(str(p.get("text", "")) for p in parts).strip()
        usage = data.get("usageMetadata") or {}
        return texto, int(usage.get("promptTokenCount", 0)), int(usage.get("candidatesTokenCount", 0))

    if proveedor in ("openai", "groq", "ollama", "lmstudio"):
        choices = data.get("choices") or []
        if not choices:
            raise ErrorProveedorLLM(f"Respuesta de {proveedor} sin choices")
        texto = str((choices[0].get("message") or {}).get("content", "")).strip()
        texto = re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL).strip()
        usage = data.get("usage") or {}
        return texto, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))

    if proveedor == "anthropic":
        if data.get("stop_reason") == "refusal":
            raise ErrorProveedorLLM("Claude declinó la petición (stop_reason=refusal)")
        content = data.get("content") or []
        texto = "".join(str(c.get("text", "")) for c in content if c.get("type") == "text").strip()
        usage = data.get("usage") or {}
        return texto, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))

    raise ErrorProveedorLLM(f"Proveedor LLM no soportado: '{proveedor}'")


def _http_post_json(url: str, headers: dict[str, str], payload: dict, timeout: float = 15.0) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_get_json(url: str, timeout: float = 5.0) -> dict:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def verificar_conexion_llm(config: ConfigAgente, http_get=None, http_post=None) -> dict:
    """Verifica el proveedor LLM: lista modelos en local o hace una llamada mínima en la nube."""
    if not config.tiene_llm:
        return {
            "ok": False,
            "modo": "fallback_determinista",
            "detalle": "Sin proveedor LLM configurado; se usará plantilla determinista.",
        }

    if config.llm_provider == "ollama":
        raiz = (config.llm_base_url or "http://127.0.0.1:11434/v1/chat/completions").split("/v1/")[0].rstrip("/")
        getter = http_get or _http_get_json
        try:
            data = getter(f"{raiz}/api/tags", 5.0)
            modelos = [str(m.get("name", "")) for m in (data.get("models") or []) if m.get("name")]
            objetivo = config.llm_model
            disponible = any(m == objetivo or m.split(":")[0] == objetivo.split(":")[0] for m in modelos)
            return {
                "ok": disponible,
                "proveedor": "ollama",
                "endpoint": raiz,
                "modelo_configurado": objetivo,
                "modelos_instalados": modelos,
                "sugerencia": (
                    "Listo para usar en local ($0 USD)."
                    if disponible
                    else f"Descarga el modelo con: ollama pull {objetivo}"
                ),
            }
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            return {
                "ok": False,
                "proveedor": "ollama",
                "endpoint": raiz,
                "modelo_configurado": config.llm_model,
                "modelos_instalados": [],
                "detalle": str(exc),
                "sugerencia": "Inicia Ollama (`ollama serve`) y descarga el modelo (`ollama pull qwen2.5:3b`).",
            }

    if config.llm_provider == "lmstudio":
        raiz = (config.llm_base_url or "http://127.0.0.1:1234/v1/chat/completions").split("/v1/")[0].rstrip("/")
        getter = http_get or _http_get_json
        try:
            data = getter(f"{raiz}/v1/models", 5.0)
            modelos = [str(m.get("id", "")) for m in (data.get("data") or []) if m.get("id")]
            return {
                "ok": bool(modelos),
                "proveedor": "lmstudio",
                "endpoint": raiz,
                "modelo_configurado": config.llm_model,
                "modelos_instalados": modelos,
            }
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            return {
                "ok": False,
                "proveedor": "lmstudio",
                "endpoint": raiz,
                "modelo_configurado": config.llm_model,
                "detalle": str(exc),
            }

    # Proveedor en la nube: una llamada mínima real (cuesta una fracción de centavo)
    # para comprobar key, modelo y red antes de la demo.
    ping = MensajePrompt(system_prompt="Responde solo con la palabra OK.", user_prompt="ping")
    try:
        resp = invocar_llm(ping, config, http_post=http_post, reintentos=1)
        return {
            "ok": bool(resp.texto),
            "proveedor": config.llm_provider,
            "modelo_configurado": config.llm_model,
            "respuesta": resp.texto[:40],
            "latencia_ms": resp.latencia_ms,
            "tokens_entrada": resp.tokens_entrada,
            "tokens_salida": resp.tokens_salida,
            "costo_usd": resp.costo_estimado_usd,
        }
    except ErrorProveedorLLM as exc:
        return {
            "ok": False,
            "proveedor": config.llm_provider,
            "modelo_configurado": config.llm_model,
            "detalle": str(exc),
            "sugerencia": "Revisa la key y el modelo en .env; sin LLM el agente usa la plantilla.",
        }


def invocar_llm(
    prompt: MensajePrompt,
    config: ConfigAgente,
    http_post=None,
    reintentos: int = 2,
    timeout: float | None = None,
) -> RespuestaLLM:
    """Ejecuta la llamada HTTP al LLM con reintentos ante fallos transitorios."""
    if not config.tiene_llm:
        raise ErrorProveedorLLM("No hay credenciales LLM configuradas en .env o entorno")

    timeout_eff = timeout if timeout is not None else (45.0 if config.es_llm_local else 30.0)
    poster = http_post or _http_post_json
    url, headers, payload = construir_peticion_llm(
        prompt=prompt,
        proveedor=config.llm_provider,
        modelo=config.llm_model,
        api_key=config.llm_api_key,
        base_url=config.llm_base_url,
    )

    ultimo_error: Exception | None = None
    inicio = time.perf_counter()
    for intento in range(reintentos):
        try:
            data = poster(url, headers, payload, timeout_eff)
            texto, tok_in, tok_out = parsear_respuesta_llm(data, config.llm_provider)
            latencia_ms = int((time.perf_counter() - inicio) * 1000)
            costo = estimar_costo_usd(config.llm_model, tok_in, tok_out, proveedor=config.llm_provider)
            return RespuestaLLM(
                texto=texto,
                proveedor=config.llm_provider,
                modelo=config.llm_model,
                tokens_entrada=tok_in,
                tokens_salida=tok_out,
                costo_estimado_usd=costo,
                latencia_ms=latencia_ms,
                modo_redaccion="llm",
            )
        except urllib.error.HTTPError as exc:
            ultimo_error = exc
            if exc.code < 500 and exc.code != 429:
                try:
                    detalle = exc.read().decode("utf-8", "replace")[:300]
                except Exception:  # noqa: BLE001
                    detalle = ""
                raise ErrorProveedorLLM(f"Error HTTP {exc.code} en LLM ({config.llm_provider}): {detalle}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ErrorProveedorLLM) as exc:
            ultimo_error = exc
        if intento < reintentos - 1:
            time.sleep(0.5 * (2**intento))

    raise ErrorProveedorLLM(f"Fallo LLM tras {reintentos} intentos: {ultimo_error}") from ultimo_error


def redactar_alerta_con_respaldo(
    alerta: Mapping,
    config: ConfigAgente,
    http_post=None,
    usar_llm: bool = True,
) -> tuple[str, RespuestaLLM, bool, tuple[str, ...]]:
    """Redacta la alerta vía LLM + guardrail numérico, con degradación elegante a plantilla."""
    if usar_llm and config.tiene_llm:
        prompt = construir_prompt_alerta(alerta)
        try:
            resp = invocar_llm(prompt, config, http_post=http_post)
            valido, motivos = validar_mensaje_alerta(resp.texto, alerta)
            if valido:
                return resp.texto, resp, True, ()
            logger.warning("Respuesta LLM rechazada por guardrail (%s): %s", alerta["zona"], motivos)
        except ErrorProveedorLLM as exc:
            logger.warning("Fallo LLM en %s, usando fallback determinista: %s", alerta["zona"], exc)
            motivos = (str(exc),)
    else:
        motivos = ("sin_llm_o_desactivado",)

    texto_fallback = renderizar_mensaje_determinista(alerta)
    valido_fb, motivos_fb = validar_mensaje_alerta(texto_fallback, alerta)
    resp_fb = RespuestaLLM(
        texto=texto_fallback,
        proveedor=config.llm_provider or "determinista",
        modelo=config.llm_model or "plantilla_v1",
        tokens_entrada=0,
        tokens_salida=0,
        costo_estimado_usd=0.0,
        latencia_ms=0,
        modo_redaccion="fallback_determinista",
    )
    return texto_fallback, resp_fb, valido_fb, motivos if not valido_fb else motivos_fb


def redactar_consolidado_con_respaldo(
    alertas_restantes: Sequence[Mapping],
    timestamp_ref: str,
    config: ConfigAgente,
    http_post=None,
    usar_llm: bool = True,
) -> tuple[str, RespuestaLLM, bool, tuple[str, ...]]:
    """Redacta el consolidado anti-fatiga con LLM y fallback determinista."""
    if usar_llm and config.tiene_llm:
        prompt = construir_prompt_tormenta_consolidada(alertas_restantes, timestamp_ref)
        try:
            resp = invocar_llm(prompt, config, http_post=http_post)
            if resp.texto and all(str(a["zona"]).lower() in resp.texto.lower() for a in alertas_restantes):
                return resp.texto, resp, True, ()
            logger.warning("Consolidado LLM omitió alguna zona; usando plantilla determinista")
        except ErrorProveedorLLM as exc:
            logger.warning("Fallo LLM en consolidado, usando fallback: %s", exc)

    texto_fb = renderizar_consolidado_determinista(alertas_restantes, timestamp_ref)
    resp_fb = RespuestaLLM(
        texto=texto_fb,
        proveedor=config.llm_provider or "determinista",
        modelo=config.llm_model or "plantilla_v1",
        tokens_entrada=0,
        tokens_salida=0,
        costo_estimado_usd=0.0,
        latencia_ms=0,
        modo_redaccion="fallback_determinista",
    )
    return texto_fb, resp_fb, True, ()
