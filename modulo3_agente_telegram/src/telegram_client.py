"""Cliente HTTP para Telegram Bot API con reintentos, verificación y dry-run."""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request

from modelos_agente import ResultadoTelegram

logger = logging.getLogger("rappi.modulo3.telegram")


class ErrorTelegramAPI(RuntimeError):
    """Error al comunicarse con la API de Telegram."""


def _http_post_json(url: str, payload: dict, timeout: float = 10.0) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_get_json(url: str, timeout: float = 10.0) -> dict:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def enviar_mensaje_telegram(
    texto: str,
    bot_token: str,
    chat_id: str,
    dry_run: bool = False,
    http_post=None,
    reintentos: int = 2,
) -> ResultadoTelegram:
    """Envía un mensaje a Telegram o devuelve simulación limpia si `dry_run=True`."""
    if dry_run:
        return ResultadoTelegram(
            enviado=False,
            message_id=None,
            chat_id=chat_id or "dry-run",
            modo_envio="dry_run",
        )

    if not bot_token or not chat_id:
        raise ErrorTelegramAPI(
            "Faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID. "
            "Configúralos en repository/.env o usa --dry-run para vista previa local."
        )

    poster = http_post or _http_post_json
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": texto,
        "disable_web_page_preview": True,
    }

    ultimo_error: Exception | None = None
    for intento in range(reintentos):
        try:
            resp = poster(url, payload, 10.0)
            if not resp.get("ok"):
                raise ErrorTelegramAPI(f"Telegram API respondió ok=False: {resp}")
            msg_id = (resp.get("result") or {}).get("message_id")
            logger.info("Mensaje enviado a Telegram (chat=%s, message_id=%s)", chat_id, msg_id)
            return ResultadoTelegram(
                enviado=True,
                message_id=int(msg_id) if msg_id is not None else None,
                chat_id=str(chat_id),
                modo_envio="telegram_api",
            )
        except urllib.error.HTTPError as exc:
            ultimo_error = exc
            if exc.code < 500 and exc.code != 429:
                return ResultadoTelegram(
                    enviado=False,
                    message_id=None,
                    chat_id=str(chat_id),
                    modo_envio="error",
                    error=f"HTTP {exc.code}: {exc.reason}",
                )
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ErrorTelegramAPI) as exc:
            ultimo_error = exc
        if intento < reintentos - 1:
            time.sleep(0.5 * (2**intento))

    return ResultadoTelegram(
        enviado=False,
        message_id=None,
        chat_id=str(chat_id),
        modo_envio="error",
        error=str(ultimo_error),
    )


def verificar_conexion_bot(bot_token: str, http_get=None) -> dict:
    """Verifica el token con `getMe` y detecta chats recientes vía `getUpdates`."""
    if not bot_token:
        raise ErrorTelegramAPI("Falta TELEGRAM_BOT_TOKEN en .env o entorno")
    getter = http_get or _http_get_json
    me = getter(f"https://api.telegram.org/bot{bot_token}/getMe", 10.0)
    updates = getter(f"https://api.telegram.org/bot{bot_token}/getUpdates", 10.0)

    chats = {}
    for upd in updates.get("result") or []:
        msg = (upd.get("message") or upd.get("channel_post") or upd.get("my_chat_member")  # my_chat_member: bot agregado a un grupo
               or upd.get("chat_member") or {})
        chat = msg.get("chat") or {}
        if "id" in chat:
            chats[chat["id"]] = chat.get("title") or chat.get("username") or chat.get("first_name", "")

    return {
        "ok": bool(me.get("ok")),
        "bot_username": (me.get("result") or {}).get("username"),
        "chats_detectados": [{"chat_id": k, "nombre": v} for k, v in chats.items()],
    }
