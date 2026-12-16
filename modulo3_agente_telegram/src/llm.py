"""Llamada al LLM (Anthropic u Ollama) para redactar las dos frases de la alerta.

Flujo de `redactar_frases`: un intento, si el guardrail lo rechaza un reintento con los motivos,
y si vuelve a fallar se usa la plantilla. Siempre devuelve frases publicables.
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from typing import Mapping

from config import ConfigAgente
from modelos_agente import MensajePrompt, RespuestaLLM
from prompts import ESQUEMA_FRASES, construir_prompt_alerta, frases_plantilla, validar_frases

logger = logging.getLogger("rappi.modulo3.llm")

# USD por millón de tokens (entrada, salida). Fuente: precios publicados por Anthropic.
PRECIOS_USD_1M = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


class ErrorProveedorLLM(RuntimeError):
    """El proveedor no respondió o respondió algo inutilizable."""


def estimar_costo_usd(modelo: str, tokens_in: int, tokens_out: int, proveedor: str) -> float:
    if proveedor == "ollama":
        return 0.0
    entrada, salida = PRECIOS_USD_1M.get(modelo, (4.00, 20.00))
    return round(tokens_in / 1e6 * entrada + tokens_out / 1e6 * salida, 6)


def construir_peticion(prompt: MensajePrompt, config: ConfigAgente, esquema: dict | None) -> tuple[str, dict, dict]:
    """Devuelve (url, headers, payload) para el proveedor configurado."""
    if config.llm_provider == "anthropic":
        # Los modelos Claude 5 razonan antes de responder: effort "low" lo mantiene corto y
        # max_tokens deja margen. "fallbacks" reintenta en el servidor si el modelo declina.
        salida: dict = {"effort": "low"}
        if esquema:
            salida["format"] = {"type": "json_schema", "schema": esquema}
        return (
            "https://api.anthropic.com/v1/messages",
            {
                "Content-Type": "application/json",
                "x-api-key": config.llm_api_key,
                "anthropic-version": "2023-06-01",
                "anthropic-beta": "server-side-fallback-2026-07-01",
            },
            {
                "model": config.llm_model,
                "max_tokens": 2000,
                "output_config": salida,
                "fallbacks": "default",
                "system": prompt.system_prompt,
                "messages": [{"role": "user", "content": prompt.user_prompt}],
            },
        )
    if config.llm_provider == "ollama":
        payload = {
            "model": config.llm_model,
            "stream": False,
            "keep_alive": "30m",
            "options": {"temperature": 0.2, "num_predict": 200},
            "messages": [
                {"role": "system", "content": prompt.system_prompt},
                {"role": "user", "content": prompt.user_prompt},
            ],
        }
        if esquema:
            payload["format"] = esquema
        return f"{config.ollama_host}/api/chat", {"Content-Type": "application/json"}, payload
    raise ErrorProveedorLLM(f"Proveedor LLM no soportado: '{config.llm_provider}'")


def leer_respuesta(data: Mapping, proveedor: str) -> tuple[str, int, int]:
    """Devuelve (texto, tokens_entrada, tokens_salida)."""
    if proveedor == "anthropic":
        if data.get("stop_reason") == "refusal":
            raise ErrorProveedorLLM("Claude declinó la petición (stop_reason=refusal)")
        texto = "".join(c.get("text", "") for c in data.get("content") or [] if c.get("type") == "text")
        uso = data.get("usage") or {}
        return texto.strip(), int(uso.get("input_tokens", 0)), int(uso.get("output_tokens", 0))
    texto = str((data.get("message") or {}).get("content", ""))
    texto = re.sub(r"<think>.*?</think>", "", texto, flags=re.DOTALL).strip()
    return texto, int(data.get("prompt_eval_count", 0)), int(data.get("eval_count", 0))


def _http_post_json(url: str, headers: dict, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def invocar_llm(prompt: MensajePrompt, config: ConfigAgente, esquema: dict | None = None,
                http_post=None, reintentos: int = 2) -> RespuestaLLM:
    """Hace la llamada HTTP; reintenta solo ante fallos de red, 429 o 5xx."""
    if not config.tiene_llm:
        raise ErrorProveedorLLM("No hay LLM configurado (ANTHROPIC_API_KEY o LLM_PROVIDER=ollama)")
    poster = http_post or _http_post_json
    url, headers, payload = construir_peticion(prompt, config, esquema)
    timeout = 60.0 if config.llm_provider == "ollama" else 30.0

    ultimo: Exception | None = None
    inicio = time.perf_counter()
    for intento in range(reintentos):
        try:
            texto, t_in, t_out = leer_respuesta(poster(url, headers, payload, timeout), config.llm_provider)
            return RespuestaLLM(
                texto=texto,
                proveedor=config.llm_provider,
                modelo=config.llm_model,
                tokens_entrada=t_in,
                tokens_salida=t_out,
                costo_estimado_usd=estimar_costo_usd(config.llm_model, t_in, t_out, config.llm_provider),
                latencia_ms=int((time.perf_counter() - inicio) * 1000),
                modo_redaccion="llm",
            )
        except urllib.error.HTTPError as exc:
            ultimo = exc
            if exc.code < 500 and exc.code != 429:
                detalle = exc.read().decode("utf-8", "replace")[:300]
                raise ErrorProveedorLLM(f"HTTP {exc.code} del LLM ({config.llm_provider}): {detalle}") from exc
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ErrorProveedorLLM) as exc:
            ultimo = exc
        if intento < reintentos - 1:
            time.sleep(0.5 * 2**intento)
    raise ErrorProveedorLLM(f"El LLM falló tras {reintentos} intentos: {ultimo}") from ultimo


def _respuesta_plantilla() -> RespuestaLLM:
    return RespuestaLLM(texto="", proveedor="plantilla", modelo="plantilla", tokens_entrada=0,
                        tokens_salida=0, costo_estimado_usd=0.0, latencia_ms=0, modo_redaccion="plantilla")


def redactar_frases(alerta: Mapping, timestamp_ref: str, config: ConfigAgente, http_post=None,
                    usar_llm: bool = True) -> tuple[dict, RespuestaLLM, tuple[str, ...]]:
    """Devuelve (frases, metadatos de la llamada, motivos por los que se rechazó al LLM).

    Si el LLM se usó, los metadatos suman tokens, costo y latencia de todos los intentos.
    """
    if not (usar_llm and config.tiene_llm):
        return frases_plantilla(alerta, timestamp_ref), _respuesta_plantilla(), ("plantilla (sin LLM configurado o --sin-llm)",)

    motivos: tuple[str, ...] = ()
    t_in = t_out = latencia = 0
    costo = 0.0
    for _ in range(2):  # intento + un reintento con los motivos del rechazo
        try:
            resp = invocar_llm(construir_prompt_alerta(alerta, timestamp_ref, motivos), config,
                               esquema=ESQUEMA_FRASES, http_post=http_post)
        except ErrorProveedorLLM as exc:
            logger.warning("LLM no disponible para %s: %s", alerta["zona"], exc)
            motivos = (str(exc),)
            break
        t_in, t_out = t_in + resp.tokens_entrada, t_out + resp.tokens_salida
        costo, latencia = costo + resp.costo_estimado_usd, latencia + resp.latencia_ms
        try:
            frases = json.loads(resp.texto)
        except json.JSONDecodeError:
            motivos = ("la respuesta no es JSON",)
            continue
        valido, motivos = validar_frases(frases, alerta, timestamp_ref)
        if valido:
            meta = RespuestaLLM(texto=resp.texto, proveedor=resp.proveedor, modelo=resp.modelo,
                                tokens_entrada=t_in, tokens_salida=t_out, costo_estimado_usd=round(costo, 6),
                                latencia_ms=latencia, modo_redaccion="llm")
            return {k: str(frases[k]).strip() for k in ("que_esperar", "por_que_actuar")}, meta, ()
        logger.warning("Guardrail rechazó la redacción de %s: %s", alerta["zona"], motivos)

    meta = _respuesta_plantilla()
    if t_in or t_out:  # el LLM sí se cobró aunque se descartó
        meta = RespuestaLLM(texto="", proveedor="plantilla", modelo=config.llm_model, tokens_entrada=t_in,
                            tokens_salida=t_out, costo_estimado_usd=round(costo, 6), latencia_ms=latencia,
                            modo_redaccion="plantilla")
    return frases_plantilla(alerta, timestamp_ref), meta, motivos


def verificar_conexion_llm(config: ConfigAgente, http_post=None) -> dict:
    """Hace una llamada mínima real para comprobar key, modelo y red (en Ollama además carga el modelo)."""
    if not config.tiene_llm:
        return {"ok": False, "detalle": "Sin LLM configurado: el agente usará la plantilla."}
    try:
        resp = invocar_llm(MensajePrompt("Responde solo con la palabra OK.", "ping"), config,
                           http_post=http_post, reintentos=1)
        return {"ok": bool(resp.texto), "proveedor": config.llm_provider, "modelo": config.llm_model,
                "respuesta": resp.texto[:40], "latencia_ms": resp.latencia_ms,
                "tokens_entrada": resp.tokens_entrada, "tokens_salida": resp.tokens_salida,
                "costo_usd": resp.costo_estimado_usd}
    except ErrorProveedorLLM as exc:
        sugerencia = ("Inicia Ollama y descarga el modelo: ollama pull " + config.llm_model
                      if config.llm_provider == "ollama" else "Revisa ANTHROPIC_API_KEY y LLM_MODEL en .env")
        return {"ok": False, "proveedor": config.llm_provider, "modelo": config.llm_model,
                "detalle": str(exc), "sugerencia": sugerencia}
