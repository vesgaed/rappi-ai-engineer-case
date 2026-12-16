"""Bot de Telegram del simulador: tarjetas con botones y long polling (sin URL pública).

- Un hilo envía, en orden y con pausa, lo que la simulación deja en su bandeja de salida
  (indicación de ronda, tarjetas con botones, resultados) y edita la tarjeta cuando alguien decide.
- Otro hilo lee `getUpdates` (timeout 25 s) y convierte cada botón en una decisión.

Solo librería estándar. El token nunca se imprime ni se registra.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request

logger = logging.getLogger("demo.bot")
PAUSA_ENTRE_ENVIOS_S = 3.1     # ~20 mensajes por minuto en grupos


def http_post_json(url: str, payload: dict, timeout: float = 35.0) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            return json.loads(exc.read().decode("utf-8"))
        except (ValueError, OSError):
            return {"ok": False, "error_code": exc.code, "description": f"HTTP {exc.code}"}


ETIQUETAS_BOTON = {
    "aprobar": "✅ Aprobar de {x} a {y} MXN",
    "aprobar_todas": "✅ Aprobar todas",
    "no": "❌ No actuar",
    "vigilar": "👀 Seguir vigilando",
    "subir_ya": "✅ Subir ya",
}


def teclado(decision: dict) -> dict:
    botones = []
    alerta = (decision.get("alertas") or [{}])[0]
    for op in decision["opciones"]:
        etiqueta = ETIQUETAS_BOTON[op].format(x=alerta.get("earnings_actual_mxn", ""), y=alerta.get("earnings_recomendado_mxn", ""))
        botones.append({"text": etiqueta, "callback_data": f"{decision['id']}|{op}"})
    return {"inline_keyboard": [botones]}


class BotTelegram:
    """Envía la bandeja de salida del controlador y procesa los botones."""

    def __init__(self, token: str, chat_id: str, controlador, http_post=http_post_json):
        self._base = f"https://api.telegram.org/bot{token}/"
        self.chat_id = chat_id
        self.ctl = controlador
        self.http_post = http_post
        self.offset = 0
        self.en_vuelo = 0
        self.estado = "iniciando"
        self._parar = threading.Event()

    # ------------------------------------------------------------------ API
    def _llamar(self, metodo: str, payload: dict, timeout: float = 15.0) -> dict:
        try:
            resp = self.http_post(self._base + metodo, payload, timeout)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Telegram no responde ({type(exc).__name__})") from None
        if not resp.get("ok"):
            descripcion = str(resp.get("description", "error"))
            if "message is not modified" in descripcion:
                return resp
            raise RuntimeError(f"Telegram: {descripcion}")
        return resp

    # ------------------------------------------------------------------ envío
    def procesar_salida(self, salida: dict) -> None:
        if salida["tipo"] == "texto":
            self._llamar("sendMessage", {"chat_id": self.chat_id, "text": salida["texto"]})
        elif salida["tipo"] == "tarjeta":
            self.ctl.mejorar_redaccion(salida["decision"])
            d = self.ctl.copia_decision(salida["decision"])
            if d is None:
                return
            payload = {"chat_id": self.chat_id, "text": self._texto_con_estado(d)}
            if d["estado"] == "pendiente":
                payload["reply_markup"] = teclado(d)
            resp = self._llamar("sendMessage", payload)
            self.ctl.registrar_message_id(d["id"], resp["result"]["message_id"])
        elif salida["tipo"] == "editar":
            d = self.ctl.copia_decision(salida["decision"])
            if d and d.get("message_id"):
                self._llamar("editMessageText", {"chat_id": self.chat_id, "message_id": d["message_id"],
                                                 "text": self._texto_con_estado(d)})

    @staticmethod
    def _texto_con_estado(d: dict) -> str:
        if d["estado"] == "pendiente":
            return d["texto"]
        from simulacion import ETIQUETA_OPCION
        return f"{d['texto']}\n\n{ETIQUETA_OPCION[d['estado']]} por {d['decidido_por']} · {d['decidido_en']}"

    def _bucle_envio(self) -> None:
        while not self._parar.is_set():
            salidas = self.ctl.tomar_salidas()
            if not salidas:
                time.sleep(0.4)
                continue
            self.en_vuelo = len(salidas)
            for salida in salidas:
                try:
                    self.procesar_salida(salida)
                    self.estado = "conectado"
                except Exception as exc:  # noqa: BLE001 - la demo sigue en el panel
                    self.estado = f"sin conexión: {exc}"
                    logger.warning("No se pudo enviar a Telegram: %s", exc)
                self.en_vuelo -= 1
                time.sleep(PAUSA_ENTRE_ENVIOS_S)
            self.en_vuelo = 0

    # ------------------------------------------------------------------ botones
    @staticmethod
    def nombre_de(usuario: dict) -> str:
        nombre = " ".join(p for p in (usuario.get("first_name"), usuario.get("last_name")) if p)
        return (nombre or usuario.get("username") or f"usuario {usuario.get('id', '?')}")[:40]

    def procesar_update(self, update: dict) -> None:
        self.offset = max(self.offset, int(update.get("update_id", 0)) + 1)
        callback = update.get("callback_query")
        if callback:
            persona = self.nombre_de(callback.get("from", {}))
            decision_id, _, opcion = str(callback.get("data", "")).partition("|")
            ok, texto = self.ctl.decidir_desde_canal(decision_id, opcion, persona, "telegram")
            self._llamar("answerCallbackQuery", {"callback_query_id": callback["id"], "text": texto[:190],
                                                 "show_alert": not ok})
            return
        mensaje = update.get("message") or {}
        for usuario in mensaje.get("new_chat_members") or []:
            self.ctl.unirse(self.nombre_de(usuario), "telegram")
        if str(mensaje.get("text", "")).startswith("/start") and mensaje.get("from"):
            self.ctl.unirse(self.nombre_de(mensaje["from"]), "telegram")

    def _descartar_pendientes(self) -> None:
        """Al arrancar, olvida botones pulsados antes (Telegram los guarda hasta 24 h)."""
        resp = self._llamar("getUpdates", {"offset": -1, "timeout": 0}, timeout=15)
        ultimos = resp.get("result", [])
        if ultimos:
            self.offset = int(ultimos[-1].get("update_id", 0)) + 1

    def _bucle_lectura(self) -> None:
        espera = 1.0
        try:
            self._descartar_pendientes()
        except Exception as exc:  # noqa: BLE001
            logger.warning("No se pudieron descartar pulsaciones viejas: %s", exc)
        while not self._parar.is_set():
            try:
                resp = self._llamar("getUpdates", {"offset": self.offset, "timeout": 25,
                                                   "allowed_updates": ["callback_query", "message"]}, timeout=35)
                for update in resp.get("result", []):
                    try:
                        self.procesar_update(update)
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("Botón no procesado: %s", exc)
                espera = 1.0
                if self.estado == "iniciando":
                    self.estado = "conectado"
            except Exception as exc:  # noqa: BLE001
                conflicto = "Conflict" in str(exc)
                self.estado = ("otro proceso lee este bot (409): cierra --verificar-telegram u otra demo"
                               if conflicto else f"sin conexión: {exc}")
                time.sleep(espera)
                espera = min(espera * 2, 30)

    def iniciar(self) -> None:
        for objetivo in (self._bucle_envio, self._bucle_lectura):
            threading.Thread(target=objetivo, daemon=True).start()

    def parar(self) -> None:
        self._parar.set()
