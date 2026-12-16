"""Servidor de la demo: panel web + API JSON + reloj simulado + bot de Telegram.

Uso, desde `repository/`:
    python demo/servidor.py                      # http://127.0.0.1:8080, sin Telegram
    python demo/servidor.py --telegram           # además, tarjetas con botones en el grupo del .env
    docker compose up                            # lo mismo en un contenedor (ver README)

Sin DEMO_CLAVE (lo normal en la presentación, el servidor solo escucha en 127.0.0.1) quien abre el
panel lo controla. Si se comparte por internet (ngrok), conviene definir DEMO_CLAVE en .env: entonces
solo ?clave=<DEMO_CLAVE> controla y los demás participan con su nombre.
"""

from __future__ import annotations

import argparse
import hmac
import json
import logging
import os
import secrets
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd
from shapely import wkt

import _rutas
import calibracion
import ciudad_b
import clima
import config as config_agente
import llm
import motor
import prompts
import reglas
from bot import BotTelegram
from escenarios import ESCENARIOS_DEMO
from simulacion import ETIQUETA_OPCION, ErrorDecision, Simulacion

logger = logging.getLogger("demo.servidor")
WEB_DIR = _rutas.DEMO_DIR / "web"
HERRAMIENTA = _rutas.DEMO_DIR / "herramienta_analisis" / "herramienta_analisis.html"
SEGUNDOS_POR_HORA = 30
MAX_REDACCIONES_LLM = 30
ESPERA_INYECCION_S = 30
MAX_CUERPO = 16_000
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}


def construir_mapa() -> list[dict]:
    """Polígonos simplificados de las 14 zonas, proyectados a un lienzo SVG de 600 × 520."""
    pol = pd.read_csv(_rutas.MODULO1_DIR / "data" / "processed" / "zone_polygons_clean.csv")
    geoms = {f.zone: wkt.loads(f.geometry_wkt).simplify(0.002, preserve_topology=True) for f in pol.itertuples()}
    xs = [c[0] for g in geoms.values() for p in getattr(g, "geoms", [g]) for c in p.exterior.coords]
    ys = [c[1] for g in geoms.values() for p in getattr(g, "geoms", [g]) for c in p.exterior.coords]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    escala = min(580 / (x1 - x0), 500 / (y1 - y0))

    def punto(x: float, y: float) -> str:
        return f"{(x - x0) * escala + 10:.1f},{(y1 - y) * escala + 10:.1f}"

    salida = []
    for zona, g in geoms.items():
        partes = getattr(g, "geoms", [g])
        ruta = " ".join("M" + " L".join(punto(x, y) for x, y in p.exterior.coords) + " Z" for p in partes)
        c = g.representative_point()
        cx, cy = punto(c.x, c.y).split(",")
        salida.append({"zona": zona, "nombre": prompts.nombre_visible(zona), "d": ruta, "cx": float(cx), "cy": float(cy)})
    return salida


def construir_modulos(refs) -> dict:
    """Lo que la pestaña Módulos muestra del Módulo 2 y 3, con el mismo código entregado."""
    pron, ref = clima.obtener_pronostico_demo(escenario="frente_sur")
    alertas = reglas.evaluar_pronostico(pron, ref, refs)
    ts_ref = ref.strftime("%Y-%m-%d %H:%M")
    ejemplo = alertas[0]
    return {
        "salida_2c": "\n\n".join(motor.formatear_alerta_texto(a) for a in alertas),
        "hora_2c": ts_ref,
        "umbrales": {"ratio_alerta": reglas.UMBRAL_RATIO_ALERTA, "critico": reglas.UMBRAL_CRITICO,
                     "prima_min": reglas.PRIMA_MIN_MXN, "tope": reglas.EARNINGS_MAX_MXN,
                     "lluvia_mm": {f"{nivel} · {'pico' if pico else 'fuera de pico'}": mm
                                   for (nivel, pico), mm in reglas.UMBRALES_LLUVIA_MM.items()},
                     "k": round(refs.k, 5)},
        "mensaje_m3": prompts.renderizar_mensaje(ejemplo, prompts.frases_plantilla(ejemplo, ts_ref), ts_ref),
        "frases_ejemplo": prompts.frases_plantilla(ejemplo, ts_ref),
        "_alerta": ejemplo,
        "_ts_ref": ts_ref,
    }


MAX_PARTICIPANTES = 60
CLAVES_DEBILES = {"cambia-esta-clave", "cambiar", "demo", "clave", "password", "1234567890"}


def leer_env() -> dict[str, str]:
    ruta = _rutas.REPO_DIR / ".env"
    valores = config_agente.parsear_env_texto(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    return {**valores, **{k: v for k, v in os.environ.items() if k in ("DEMO_CLAVE",) or k.startswith(("TELEGRAM_", "LLM_", "ANTHROPIC_", "OLLAMA_"))}}


class Demo:
    """Controlador: un solo estado, protegido por un candado. Bot y panel aplican eventos aquí."""

    def __init__(self, refs, cal, cfg, clave: str, escenario: str = "tormenta_pico", semilla: int = 7,
                 usar_llm: bool = True):
        self.refs, self.cal, self.cfg, self.clave = refs, cal, cfg, clave
        self.lock = threading.RLock()
        self.sim = Simulacion(refs, cal, escenario, semilla)
        self.corriendo = False
        self.velocidad = 1
        self.ultimo_avance = time.monotonic()
        self.permitir_inyeccion = False
        self.ultima_inyeccion: dict[str, float] = {}
        self.usar_llm = bool(usar_llm and cfg.tiene_llm)
        self.redacciones_llm = 0
        self.bot: BotTelegram | None = None
        self.envio_real = {"estado": "sin usar", "salida": ""}
        self.mapa = construir_mapa()
        self.modulos = construir_modulos(refs)

    # ------------------------------------------------------------------ permisos
    def es_presentador(self, clave: str | None) -> bool:
        if not self.clave:  # sin clave configurada: panel abierto (uso local)
            return True
        return bool(clave) and hmac.compare_digest(str(clave).encode("utf-8"), self.clave.encode("utf-8"))

    # ------------------------------------------------------------------ bandeja para el bot
    def tomar_salidas(self) -> list[dict]:
        with self.lock:
            salidas, self.sim.salidas = self.sim.salidas, []
            return salidas

    def cola_vacia(self) -> bool:
        if self.bot is None:
            return True
        with self.lock:
            return not self.sim.salidas and self.bot.en_vuelo == 0

    def copia_decision(self, decision_id: str) -> dict | None:
        with self.lock:
            try:
                return json.loads(json.dumps(self.sim.decision(decision_id), default=str))
            except ErrorDecision:
                return None

    def registrar_message_id(self, decision_id: str, message_id: int) -> None:
        with self.lock:
            self.sim.decision(decision_id)["message_id"] = message_id

    def mejorar_redaccion(self, decision_id: str) -> None:
        """Redacta con el LLM (Módulo 3, con su guardrail) fuera del candado; tope de 30 por sesión."""
        with self.lock:
            d = self.sim.decision(decision_id)
            if not self.usar_llm or d["tipo"] == "CONSOLIDADO" or self.redacciones_llm >= MAX_REDACCIONES_LLM:
                return
            self.redacciones_llm += 1
            alerta, ts_ref = dict(d["alertas"][0]), d["ts_ref"]
        frases, meta, _motivos = llm.redactar_frases(alerta, ts_ref, self.cfg)
        texto = prompts.renderizar_mensaje(alerta, frases, ts_ref, simulacion=True)
        with self.lock:
            d = self.sim.decision(decision_id)
            d["texto"], d["redaccion"] = texto, meta.modo_redaccion

    # ------------------------------------------------------------------ eventos
    def unirse(self, nombre: str, canal: str) -> None:
        with self.lock:
            self.sim.unirse(nombre, canal)

    def decidir_desde_canal(self, decision_id: str, opcion: str, persona: str, canal: str) -> tuple[bool, str]:
        with self.lock:
            self.sim.unirse(persona, canal)
            try:
                d = self.sim.decidir(decision_id, opcion, persona)
            except ErrorDecision as exc:
                return False, str(exc)
            return True, f"{ETIQUETA_OPCION[d['estado']]} · {', '.join(map(prompts.nombre_visible, d['zonas']))}"

    def accion(self, datos: dict, presentador: bool) -> dict:
        tipo = str(datos.get("accion", ""))
        nombre = str(datos.get("nombre", "")).strip()[:40]
        with self.lock:
            if tipo == "unirse":
                if not nombre:
                    raise ErrorDecision("Escribe tu nombre.")
                if len(self.sim.participantes) >= MAX_PARTICIPANTES and nombre not in self.sim.participantes:
                    raise ErrorDecision("La sala está llena.")
                self.sim.unirse(nombre, "web")
                return {"ok": True}
            if tipo == "decidir":
                if not nombre and not presentador:
                    raise ErrorDecision("Escribe tu nombre antes de decidir.")
                ok, texto = self.decidir_desde_canal(str(datos.get("decision")), str(datos.get("opcion")),
                                                     nombre or "Presentador", "web")
                if not ok:
                    raise ErrorDecision(texto)
                return {"ok": True, "mensaje": texto}
            if tipo == "inyectar":
                if not (presentador or self.permitir_inyeccion):
                    raise ErrorDecision("El presentador no ha habilitado la inyección de lluvia.")
                if not presentador:
                    ahora = time.monotonic()
                    # límite global (no por nombre: los nombres no se verifican)
                    if ahora - self.ultima_inyeccion.get("*", -1e9) < ESPERA_INYECCION_S:
                        raise ErrorDecision("Ya se inyectó lluvia hace menos de 30 s. Espera un momento.")
                    self.ultima_inyeccion["*"] = ahora
                self.sim.inyectar_lluvia(str(datos.get("zona")), float(datos.get("mm", 0)), int(datos.get("en_horas", 1)))
                return {"ok": True}
            if not presentador:
                raise PermissionError("Solo el presentador puede hacer eso.")
            return self._accion_presentador(tipo, datos)

    def _accion_presentador(self, tipo: str, datos: dict) -> dict:
        sim = self.sim
        if tipo == "iniciar":
            self.corriendo, self.ultimo_avance = True, time.monotonic()
        elif tipo == "pausar":
            self.corriendo = False
        elif tipo == "velocidad":
            self.velocidad = 2 if int(datos.get("valor", 1)) == 2 else 1
        elif tipo == "saltar":
            sim.avanzar(forzar=True)
            self.ultimo_avance = time.monotonic()
        elif tipo == "terminar":
            sim.terminar()
            self.corriendo = False
        elif tipo == "reiniciar":
            escenario = str(datos.get("escenario") or sim.escenario)
            semilla = int(datos.get("semilla") or sim.semilla)
            participantes, asignaciones = sim.participantes, sim.asignaciones
            self.sim = Simulacion(self.refs, self.cal, escenario, semilla)
            self.sim.participantes, self.sim.asignaciones = participantes, asignaciones
            self.corriendo = False
        elif tipo == "asignar":
            zonas = [z for z in datos.get("zonas", []) if isinstance(z, str)]
            if datos.get("toda_la_ciudad"):
                zonas = list(sim.zonas)
            sim.asignar(str(datos.get("nombre", ""))[:40], zonas)
        elif tipo == "permitir_inyeccion":
            self.permitir_inyeccion = bool(datos.get("valor"))
        elif tipo == "usar_llm":
            self.usar_llm = bool(datos.get("valor")) and self.cfg.tiene_llm
        elif tipo == "pronostico_3h":
            sim.forzar_3h = {"llega": True, "se_cae": False}.get(str(datos.get("valor")))
        elif tipo == "guia_tormenta":   # demo guiada: tormenta fuerte en 2 h, por 2 horas
            zona, mm = str(datos.get("zona")), float(datos.get("mm", 8.0))
            sim.inyectar_lluvia(zona, mm, 2)
            sim.inyectar_lluvia(zona, mm, 3)
        elif tipo == "guia_falso":
            sim.pronostico_falso(str(datos.get("zona")), float(datos.get("mm", 6.0)))
        elif tipo == "choque":
            sim.choque(str(datos.get("zona")), float(datos.get("repartidores", 0)), float(datos.get("pedidos", 0)))
        elif tipo in ("envio_real", "envio_ejemplo"):
            if self.envio_real["estado"] == "enviando":
                raise ErrorDecision("Ya hay un envío a Telegram en curso.")
            if not self.cfg.tiene_telegram:
                raise ErrorDecision("Faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID en .env.")
            self.envio_real = {"estado": "enviando", "salida": ""}
            modo = "ejemplo" if tipo == "envio_ejemplo" else "clima_ahora"
            threading.Thread(target=self._envio_real, args=(modo,), daemon=True).start()
        else:
            raise ErrorDecision(f"Acción desconocida: {tipo}")
        return {"ok": True}

    def _envio_real(self, modo: str = "clima_ahora") -> None:
        """Corre el agente real del Módulo 3 y envía al grupo de Telegram.

        clima_ahora: pronóstico real de Open-Meteo (si no llueve, llega "sin riesgo").
        ejemplo:     tormenta simulada (escenario tormenta_pico); los mensajes llegan marcados [SIMULACIÓN].
        """
        extra = (["--demo", "--limpiar-memoria"] if modo == "ejemplo"
                 else ["--confirmar-sin-riesgo", "--sin-memoria"])
        if not self.usar_llm:
            extra.append("--sin-llm")
        cmd = [sys.executable, str(_rutas.REPO_DIR / "modulo3_agente_telegram" / "agente.py"), "--enviar", *extra]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                 timeout=180, cwd=_rutas.REPO_DIR, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            salida = (res.stdout + res.stderr).strip().splitlines()[-25:]
            estado = "enviado" if res.returncode == 0 else f"falló (código {res.returncode})"
        except subprocess.TimeoutExpired:
            salida, estado = ["El agente tardó más de 3 minutos."], "falló"
        with self.lock:
            self.envio_real = {"estado": estado, "salida": "\n".join(salida)}

    # ------------------------------------------------------------------ reloj
    def tick(self) -> None:
        with self.lock:
            if not self.bot:
                self.sim.salidas.clear()
            # El reloj no espera decisiones: lo que nadie decide antes de que pase la hora queda como "no actuó".
            # Solo espera a que salgan los mensajes de la ronda, para que panel y grupo no se desfasen.
            if not self.corriendo or self.sim.terminada or not self.cola_vacia():
                return
            if time.monotonic() - self.ultimo_avance >= SEGUNDOS_POR_HORA / self.velocidad:
                self.sim.avanzar(forzar=True)
                self.ultimo_avance = time.monotonic()
                if self.sim.terminada:
                    self.corriendo = False

    def bucle_reloj(self) -> None:
        while True:
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - el reloj no debe morir
                logger.exception("Error en el reloj de la simulación")
            time.sleep(0.25)

    # ------------------------------------------------------------------ vista
    def estado(self, presentador: bool) -> dict:
        with self.lock:
            e = self.sim.estado_publico()
            pendientes = e["pendientes"]
            if self.sim.terminada:
                reloj = "terminada"
            elif not self.cola_vacia():
                reloj = "enviando a Telegram"
            else:
                reloj = "corriendo" if self.corriendo else "en pausa"
            restante = max(0.0, SEGUNDOS_POR_HORA / self.velocidad - (time.monotonic() - self.ultimo_avance))
            e.update({
                "presentador": presentador,
                "estado_reloj": reloj,
                "segundos_para_avanzar": round(restante) if self.corriendo and not self.sim.terminada else None,
                "velocidad": self.velocidad,
                "permitir_inyeccion": self.permitir_inyeccion,
                "telegram": self.bot.estado if self.bot else "apagado",
                "llm": {"activo": self.usar_llm, "usadas": self.redacciones_llm, "tope": MAX_REDACCIONES_LLM,
                        "disponible": self.cfg.tiene_llm},
                "pronostico_3h_forzado": {None: "lo decide el mundo", True: "llega", False: "se cae"}[self.sim.forzar_3h],
                "escenarios": {k: v["titulo"] for k, v in ESCENARIOS_DEMO.items()},
            })
            if presentador:
                e["envio_real"] = self.envio_real
            return e


class Manejador(BaseHTTPRequestHandler):
    demo: Demo

    def log_message(self, formato: str, *args) -> None:  # silencio: el sondeo cada 2 s ensucia la consola
        return

    def _json(self, datos: object, estado: int = 200) -> None:
        cuerpo = json.dumps(datos, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(estado)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _archivo(self, ruta: Path) -> None:
        if not ruta.exists():
            self._json({"error": "no existe"}, 404)
            return
        cuerpo = ruta.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", TIPOS.get(ruta.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _clave(self, consulta: dict) -> str | None:
        return self.headers.get("X-Demo-Clave") or (consulta.get("clave") or [None])[0]

    def do_GET(self) -> None:  # noqa: N802
        try:
            self._get()
        except Exception:  # noqa: BLE001
            logger.exception("Error en GET %s", self.path)
            self._json({"error": "error interno"}, 500)

    def _get(self) -> None:
        url = urlparse(self.path)
        consulta = parse_qs(url.query)
        rutas = {"/": WEB_DIR / "index.html", "/app.js": WEB_DIR / "app.js", "/estilos.css": WEB_DIR / "estilos.css",
                 "/herramienta": HERRAMIENTA}
        if url.path in rutas:
            self._archivo(rutas[url.path])
        elif url.path == "/api/estado":
            self._json(self.demo.estado(self.demo.es_presentador(self._clave(consulta))))
        elif url.path == "/api/mapa":
            self._json(self.demo.mapa)
        elif url.path == "/api/modulos":
            self._json({k: v for k, v in self.demo.modulos.items() if not k.startswith("_")})
        else:
            self._json({"error": "no existe"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        url = urlparse(self.path)
        try:
            largo = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            largo = -1
        if not 0 <= largo <= MAX_CUERPO:
            self.close_connection = True   # el cuerpo no se lee: se cierra la conexión
            self._json({"error": "Content-Length inválido o petición demasiado grande"}, 413)
            return
        try:
            datos = json.loads(self.rfile.read(largo) or b"{}")
            if not isinstance(datos, dict):
                raise ValueError
            presentador = self.demo.es_presentador(self._clave(parse_qs(url.query)))
        except (ValueError, UnicodeError):
            self._json({"error": "JSON o clave inválidos"}, 400)
            return
        try:
            if url.path == "/api/accion":
                self._json(self.demo.accion(datos, presentador))
            elif url.path == "/api/guardrail":
                frases = {k: str(datos.get(k, ""))[:400] for k in ("que_esperar", "por_que_actuar")}
                m = self.demo.modulos
                valido, motivos = prompts.validar_frases(frases, m["_alerta"], m["_ts_ref"])
                self._json({"valido": valido, "motivos": list(motivos),
                            "mensaje": prompts.renderizar_mensaje(m["_alerta"], frases, m["_ts_ref"]) if valido else ""})
            elif url.path == "/api/ciudad_b":
                self._json(ciudad_b.correr_ciudad_b(self.demo.refs, self.demo.cal, str(datos.get("caso", "parecida")),
                                                    int(datos.get("n", 12))))
            else:
                self._json({"error": "no existe"}, 404)
        except PermissionError as exc:
            self._json({"error": str(exc)}, 403)
        except (ErrorDecision, ValueError, TypeError) as exc:
            self._json({"error": str(exc)}, 400)
        except Exception:  # noqa: BLE001
            logger.exception("Error en POST %s", self.path)
            self._json({"error": "error interno"}, 500)


def crear_servidor(demo: Demo, host: str, puerto: int) -> ThreadingHTTPServer:
    manejador = type("ManejadorDemo", (Manejador,), {"demo": demo})
    return ThreadingHTTPServer((host, puerto), manejador)


def main() -> int:
    p = argparse.ArgumentParser(description="Demo en vivo: simulador de operación con lluvia")
    p.add_argument("--host", default=os.environ.get("DEMO_HOST", "127.0.0.1"))
    p.add_argument("--puerto", type=int, default=int(os.environ.get("DEMO_PUERTO", "8080")))
    p.add_argument("--escenario", default="tormenta_pico", choices=sorted(ESCENARIOS_DEMO))
    p.add_argument("--semilla", type=int, default=7)
    p.add_argument("--telegram", action="store_true", default=os.environ.get("DEMO_TELEGRAM") == "1",
                   help="Envía las tarjetas al grupo de TELEGRAM_CHAT_ID y escucha los botones")
    p.add_argument("--sin-llm", action="store_true", help="Redacta solo con plantilla")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    env = leer_env()
    cfg = config_agente.construir_configuracion(env)
    clave = (env.get("DEMO_CLAVE") or "").strip()
    if clave and (len(clave) < 10 or clave.lower() in CLAVES_DEBILES):
        clave = secrets.token_urlsafe(8)
        print("DEMO_CLAVE es muy corta o es un ejemplo conocido: se usa una clave temporal.")
    refs = reglas.cargar_referencias()
    demo = Demo(refs, calibracion.calcular_calibracion(), cfg, clave, args.escenario, args.semilla, not args.sin_llm)
    if args.telegram:
        if not cfg.tiene_telegram:
            print("Faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID en .env: sigo sin Telegram.")
        else:
            demo.bot = BotTelegram(cfg.telegram_bot_token, cfg.telegram_chat_id, demo)
            demo.bot.iniciar()
    threading.Thread(target=demo.bucle_reloj, daemon=True).start()

    servidor = crear_servidor(demo, args.host, args.puerto)
    local = f"http://127.0.0.1:{args.puerto}"
    print(f"Demo lista en {local}")
    if not clave:
        print(f"Panel abierto en {local} (sin clave: quien lo abre lo controla)")
    elif clave == (env.get("DEMO_CLAVE") or "").strip():
        print("Presentador: abre el panel con ?clave=<tu DEMO_CLAVE del .env>")
    else:
        print(f"Presentador: {local}/?clave={clave}   (clave temporal)")
    print(f"Telegram: {'activo' if demo.bot else 'apagado'} · LLM: {'activo' if demo.usar_llm else 'plantilla'}")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if demo.bot:
            demo.bot.parar()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
