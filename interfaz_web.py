"""Interfaz visual web local para el Sistema de Alertas Operacionales (Módulos 1, 2 y 3).

Servidor HTTP ligero sin dependencias externas adicionales (`http.server` + `shapely`).
Uso desde `repository/`:
    python interfaz_web.py --abrir
    python interfaz_web.py --port 8050
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import sys
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pandas as pd
from shapely import wkt
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon

REPO_DIR = Path(__file__).resolve().parent
MODULO1_DIR = REPO_DIR / "modulo1_diagnostico"
MODULO2_DIR = REPO_DIR / "modulo2_motor_alertas"
MODULO2_SRC = MODULO2_DIR / "src"
MODULO3_DIR = REPO_DIR / "modulo3_agente_telegram"
MODULO3_SRC = MODULO3_DIR / "src"
WEB_DIR = REPO_DIR / "web"

for ruta in (str(REPO_DIR), str(MODULO2_DIR), str(MODULO2_SRC), str(MODULO3_DIR), str(MODULO3_SRC)):
    if ruta not in sys.path:
        sys.path.insert(0, ruta)

import agente  # noqa: E402
import motor  # noqa: E402
import simulador_operacion as sim  # noqa: E402
from clima import ESCENARIOS_SIMULACION, ErrorClimaAPI  # noqa: E402
from config import cargar_configuracion  # noqa: E402
from llm import verificar_conexion_llm  # noqa: E402
from memoria_y_resumen import generar_resumen_diario_historico, generar_resumen_diario_logs  # noqa: E402
from telegram_client import ErrorTelegramAPI, enviar_mensaje_telegram, verificar_conexion_bot  # noqa: E402

logger = logging.getLogger("rappi.web")

FECHAS_HISTORICAS_SUGERIDAS = [
    {"fecha": "2024-03-08 11:00", "etiqueta": "8 mar 11:00 — Tormenta severa entrando a almuerzo (sin bono)"},
    {"fecha": "2024-03-12 19:00", "etiqueta": "12 mar 19:00 — Tormenta nocturna con bono alto (93 MXN)"},
    {"fecha": "2024-03-15 11:00", "etiqueta": "15 mar 11:00 — Lluvia continua con salto valle → almuerzo"},
    {"fecha": "2024-03-20 18:00", "etiqueta": "20 mar 18:00 — Lluvia tarde-noche"},
    {"fecha": "2024-03-25 13:00", "etiqueta": "25 mar 13:00 — Lluvia en pico sin incentivo"},
    {"fecha": "2024-03-28 19:00", "etiqueta": "28 mar 19:00 — Lluvia nocturna en hora pico sin bono"},
]

FIGURAS_M1 = [
    {"archivo": "ctx_curva_horaria.png", "titulo": "Contexto: Curva horaria seca (24h)"},
    {"archivo": "p1_saturacion_zona_hora.png", "titulo": "P1: Saturación por zona y hora"},
    {"archivo": "p2_mecanismo_lluvia.png", "titulo": "P2: Mecanismo en tijera de la lluvia"},
    {"archivo": "p3_sensibilidad_zonas.png", "titulo": "P3: Sensibilidad por zona (IC 90%)"},
    {"archivo": "p4_calibracion_earnings.png", "titulo": "P4: Calibración diaria de earnings"},
    {"archivo": "p5_earnings_saturacion.png", "titulo": "P5: Dosis-respuesta de earnings"},
]


def _extraer_poligonos(geom) -> list[Polygon]:
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, (MultiPolygon, GeometryCollection)):
        salida: list[Polygon] = []
        for g in geom.geoms:
            salida.extend(_extraer_poligonos(g))
        return salida
    return []


def construir_geometria_svg_zonas(
    width: int = 760,
    height: int = 560,
    padding: int = 28,
) -> list[dict[str, Any]]:
    """Convierte los 14 polígonos WKT reales de Monterrey a paths SVG normalizados."""
    poly_df = pd.read_csv(MODULO1_DIR / "data" / "processed" / "zone_polygons_clean.csv")
    cat_df = pd.read_csv(MODULO1_DIR / "data" / "processed" / "zones_catalog_enriched.csv").set_index("zone")
    sens_df = pd.read_csv(MODULO1_DIR / "data" / "insights" / "sensibilidad_zona.csv").set_index("zone")

    cos_lat = math.cos(math.radians(25.67))
    geoms: dict[str, list[Polygon]] = {}
    xs: list[float] = []
    ys: list[float] = []

    for row in poly_df.itertuples():
        geom = wkt.loads(row.geometry_wkt).simplify(0.0008, preserve_topology=True)
        pols = _extraer_poligonos(geom)
        geoms[row.zone] = pols
        for pol in pols:
            for lon, lat in pol.exterior.coords:
                xs.append(lon * cos_lat)
                ys.append(lat)

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(1e-6, max_x - min_x)
    span_y = max(1e-6, max_y - min_y)
    escala = min((width - 2 * padding) / span_x, (height - 2 * padding) / span_y)
    off_x = (width - span_x * escala) / 2.0
    off_y = (height - span_y * escala) / 2.0

    def proyectar(lon: float, lat: float) -> tuple[float, float]:
        px = off_x + (lon * cos_lat - min_x) * escala
        py = height - (off_y + (lat - min_y) * escala)
        return round(px, 1), round(py, 1)

    salida: list[dict[str, Any]] = []
    for zona, pols in geoms.items():
        partes_path: list[str] = []
        for pol in pols:
            pts = [proyectar(lon, lat) for lon, lat in pol.exterior.coords]
            if pts:
                comandos = [f"M {pts[0][0]} {pts[0][1]}"] + [f"L {x} {y}" for x, y in pts[1:]] + ["Z"]
                partes_path.append(" ".join(comandos))

        cat = cat_df.loc[zona]
        sens = sens_df.loc[zona]
        cx, cy = proyectar(float(cat["longitude_center"]), float(cat["latitude_center"]))
        salida.append({
            "zone": zona,
            "svg_path": " ".join(partes_path),
            "cx": cx,
            "cy": cy,
            "nivel_sensibilidad": str(sens["nivel_sensibilidad"]),
            "d_ratio": round(float(sens["d_ratio"]), 2),
            "pct_saturadas_lluvia": round(float(sens["pct_saturadas_lluvia"]) * 100, 1),
            "description": str(cat.get("description", "")),
        })

    return salida


def api_init_payload() -> dict[str, Any]:
    """Payload inicial para poblar el Centro de Control Web."""
    return {
        "ok": True,
        "estado": sim.obtener_estado_operacion(),
        "zonas_svg": construir_geometria_svg_zonas(),
        "escenarios": [
            {"id": k, "hora_ref": v["hora_ref"], "descripcion": v["descripcion"]}
            for k, v in ESCENARIOS_SIMULACION.items()
        ],
        "fechas_historicas": FECHAS_HISTORICAS_SUGERIDAS,
        "figuras": FIGURAS_M1,
    }


def api_ejecutar_payload(body: dict[str, Any]) -> dict[str, Any]:
    """Ejecuta el pipeline completo (Motor M2 + Agente M3) según los parámetros de la UI."""
    fuente = str(body.get("fuente", "escenario"))
    escenario = str(body.get("escenario", "frente_sur"))
    fecha_historica = body.get("fecha_historica") or None
    hora_ref = body.get("hora_ref") or None
    lluvia_personalizada = body.get("lluvia_personalizada") or None
    usar_llm = bool(body.get("usar_llm", True))
    usar_memoria = bool(body.get("usar_memoria", True))
    enviar_telegram = bool(body.get("enviar_telegram", False))

    kwargs_motor: dict[str, Any] = {"usar_dedup": False}
    kwargs_agente: dict[str, Any] = {
        "dry_run": not enviar_telegram,
        "usar_llm": usar_llm,
        "usar_memoria": usar_memoria,
    }

    if fuente == "vivo":
        kwargs_motor["modo"] = "vivo"
        kwargs_agente["modo"] = "vivo"
    elif fuente == "historico":
        if not fecha_historica:
            return {"ok": False, "error": "Selecciona una fecha histórica."}
        kwargs_motor["fecha_historica"] = str(fecha_historica)
        kwargs_agente["fecha_historica"] = str(fecha_historica)
    elif fuente == "personalizado":
        if not lluvia_personalizada:
            return {"ok": False, "error": "Define al menos una zona con precipitación (mm/hr)."}
        kwargs_motor.update(modo="demo", hora_ref=hora_ref, lluvia_personalizada=lluvia_personalizada)
        kwargs_agente.update(modo="demo", hora_ref=hora_ref, lluvia_personalizada=lluvia_personalizada)
    else:
        kwargs_motor.update(modo="demo", escenario=escenario)
        kwargs_agente.update(modo="demo", escenario=escenario)

    try:
        res_motor = motor.ejecutar_motor(**kwargs_motor)
        res_agente = agente.ejecutar_agente(**kwargs_agente)
    except (ErrorClimaAPI, ErrorTelegramAPI, ValueError) as exc:
        return {"ok": False, "error": str(exc)}

    mapa_zonas: dict[str, dict[str, Any]] = {}
    for a in res_motor["alertas_emitidas"]:
        mapa_zonas[a["zona"]] = {
            "riesgo": a["riesgo"],
            "tipo_alerta": a["tipo_alerta"],
            "precipitacion_mm": a["precipitacion_esperada_mm"],
            "ratio_proyectado": a["ratio_proyectado"],
            "earnings_actual_mxn": a["earnings_actual_mxn"],
            "earnings_recomendado_mxn": a["earnings_recomendado_mxn"],
            "ventana_texto": a["ventana_texto"],
        }

    return {
        "ok": True,
        "motor": res_motor,
        "agente": res_agente,
        "mapa_zonas": mapa_zonas,
        "estado": sim.obtener_estado_operacion(),
    }


def api_ciclo_payload(body: dict[str, Any]) -> dict[str, Any]:
    """Ejecuta la simulación cronológica de 5 etapas."""
    fecha = str(body.get("fecha", "2026-12-15"))
    usar_llm = bool(body.get("usar_llm", False))
    enviar_telegram = bool(body.get("enviar_telegram", False))
    try:
        ciclo = sim.simular_ciclo_operacional(
            fecha_base=fecha,
            dry_run=not enviar_telegram,
            usar_llm=usar_llm,
        )
        return {"ok": True, "ciclo": ciclo, "estado": sim.obtener_estado_operacion()}
    except (ErrorTelegramAPI, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def api_resumen_diario_payload(body: dict[str, Any]) -> dict[str, Any]:
    """Genera el resumen diario (histórico o de bitácora) y opcionalmente lo envía a Telegram."""
    fecha = str(body.get("fecha", "2024-03-08")).strip()
    enviar_telegram = bool(body.get("enviar_telegram", False))
    try:
        try:
            texto = generar_resumen_diario_historico(fecha)
            origen = "historico"
        except ValueError:
            texto = generar_resumen_diario_logs(fecha)
            origen = "logs"
        cfg = cargar_configuracion()
        tg = enviar_mensaje_telegram(
            texto,
            cfg.telegram_bot_token,
            cfg.telegram_chat_id,
            dry_run=not enviar_telegram,
        )
        return {"ok": True, "origen": origen, "texto": texto, "telegram": tg.to_dict()}
    except ErrorTelegramAPI as exc:
        return {"ok": False, "error": str(exc)}


class ManejadorWeb(BaseHTTPRequestHandler):
    """Manejador HTTP para la interfaz visual y su API JSON local."""

    server_version = "RappiOpsCenter/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        logger.debug(format, *args)

    def _enviar_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
        cuerpo = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _leer_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw.strip() else {}

    def do_GET(self) -> None:  # noqa: N802
        ruta = self.path.split("?", 1)[0]
        if ruta in ("/", "/index.html"):
            html_path = WEB_DIR / "index.html"
            if not html_path.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "Falta web/index.html")
                return
            data = html_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if ruta.startswith("/figuras/"):
            nombre = Path(ruta).name
            if not nombre.endswith(".png") or "/" in nombre or "\\" in nombre:
                self.send_error(HTTPStatus.BAD_REQUEST)
                return
            fig_path = MODULO1_DIR / "figuras" / nombre
            if not fig_path.exists():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            data = fig_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if ruta == "/api/init":
            self._enviar_json(api_init_payload())
            return

        if ruta == "/api/verificar-llm":
            cfg = cargar_configuracion()
            self._enviar_json(verificar_conexion_llm(cfg))
            return

        if ruta == "/api/verificar-telegram":
            cfg = cargar_configuracion()
            try:
                self._enviar_json(verificar_conexion_bot(cfg.telegram_bot_token))
            except ErrorTelegramAPI as exc:
                self._enviar_json({"ok": False, "error": str(exc)})
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        ruta = self.path.split("?", 1)[0]
        try:
            body = self._leer_json_body()
        except json.JSONDecodeError as exc:
            self._enviar_json({"ok": False, "error": f"JSON inválido: {exc}"}, status=HTTPStatus.BAD_REQUEST)
            return

        if ruta == "/api/ejecutar":
            self._enviar_json(api_ejecutar_payload(body))
            return
        if ruta == "/api/ciclo":
            self._enviar_json(api_ciclo_payload(body))
            return
        if ruta == "/api/resumen-diario":
            self._enviar_json(api_resumen_diario_payload(body))
            return
        if ruta == "/api/limpiar":
            res = sim.limpiar_operacion(incluye_logs=bool(body.get("incluye_logs", False)))
            self._enviar_json({"ok": True, "limpieza": res, "estado": sim.obtener_estado_operacion()})
            return

        self.send_error(HTTPStatus.NOT_FOUND)


def crear_servidor(host: str = "127.0.0.1", port: int = 8050) -> ThreadingHTTPServer:
    """Crea la instancia del servidor HTTP lista para servir o probarse en tests."""
    return ThreadingHTTPServer((host, port), ManejadorWeb)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    parser = argparse.ArgumentParser(description="Interfaz Visual Web — Rappi Operaciones Monterrey")
    parser.add_argument("--host", type=str, default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8050)
    parser.add_argument("--abrir", action="store_true", help="Abre automáticamente el navegador")
    args = parser.parse_args()

    servidor = crear_servidor(host=args.host, port=args.port)
    url = f"http://{args.host}:{servidor.server_address[1]}"
    print(f"Centro de Control Rappi Monterrey activo en: {url}")
    print("Presiona Ctrl+C para detener el servidor.")
    if args.abrir:
        webbrowser.open(url)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
