"""Agente de alertas a Telegram (Módulo 3).

Flujo: pronóstico (Open-Meteo) -> motor (Módulo 2) -> memoria -> LLM + guardrail -> Telegram.

Uso desde `repository/`:
    python modulo3_agente_telegram/agente.py --verificar-llm
    python modulo3_agente_telegram/agente.py --verificar-telegram
    python modulo3_agente_telegram/agente.py --demo                    # vista previa, no envía
    python modulo3_agente_telegram/agente.py --demo --enviar           # tormenta simulada, envío real
    python modulo3_agente_telegram/agente.py --enviar --confirmar-sin-riesgo   # clima real ahora
    python modulo3_agente_telegram/agente.py --cada-min 15 --enviar    # monitoreo continuo
    python modulo3_agente_telegram/agente.py --resumen-diario 2024-03-08 --dry-run
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import urllib.error
from pathlib import Path

import pandas as pd

MODULO3_DIR = Path(__file__).resolve().parent
REPO_DIR = MODULO3_DIR.parent
for ruta in (MODULO3_DIR / "src", REPO_DIR / "modulo2_motor_alertas", REPO_DIR / "modulo2_motor_alertas" / "src"):
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))

import motor  # noqa: E402
from clima import ESCENARIOS_SIMULACION  # noqa: E402
from config import ConfigAgente, cargar_configuracion  # noqa: E402
from deduplicacion import evaluar_deduplicacion  # noqa: E402
from llm import redactar_frases, verificar_conexion_llm  # noqa: E402
from memoria_y_resumen import (  # noqa: E402
    agrupar_alertas_antifatiga,
    cargar_memoria,
    generar_resumen_desde_logs,
    generar_resumen_real_vs_proyectado,
    guardar_memoria,
    ruta_memoria,
)
from modelos_agente import NotificacionEmitida, RespuestaLLM  # noqa: E402
from prompts import renderizar_consolidado, renderizar_mensaje, renderizar_sin_riesgo  # noqa: E402
from telegram_client import ErrorTelegramAPI, enviar_mensaje_telegram, verificar_conexion_bot  # noqa: E402

RUTA_LOG_AGENTE = REPO_DIR / "logs" / "agente_telegram.jsonl"
logger = logging.getLogger("rappi.modulo3.agente")

SIN_LLM = RespuestaLLM(texto="", proveedor="plantilla", modelo="plantilla", tokens_entrada=0, tokens_salida=0,
                       costo_estimado_usd=0.0, latencia_ms=0, modo_redaccion="plantilla")


def _registrar_log(ruta_log: Path, res_motor: dict, notificaciones: list[NotificacionEmitida], suprimidas: list[str]) -> None:
    """Auditoría: qué alertó el sistema, cuándo, por qué y cuánto costó."""
    ruta_log.parent.mkdir(parents=True, exist_ok=True)
    entrada = {
        "ejecutado_en": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
        "timestamp_referencia": res_motor["timestamp_referencia"],
        "fuente_clima": res_motor["fuente_clima"],
        "alertas_motor": len(res_motor["alertas_emitidas"]),
        "suprimidas_memoria": suprimidas,
        "costo_total_usd": round(sum(n.llm.costo_estimado_usd for n in notificaciones), 6),
        "notificaciones": [n.to_dict() for n in notificaciones],
    }
    with ruta_log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entrada, ensure_ascii=False) + "\n")


def ejecutar_agente(
    modo: str = "vivo",
    fecha_historica: str | None = None,
    escenario: str | None = None,
    hora_ref: str | None = None,
    lluvia_personalizada: str | dict | None = None,
    dry_run: bool | None = None,
    usar_llm: bool = True,
    usar_memoria: bool = True,
    limpiar_memoria: bool = False,
    confirmar_sin_riesgo: bool = False,
    minutos_proxima_revision: int = 30,
    config: ConfigAgente | None = None,
    ruta_mem: Path | None = None,
    ruta_log: Path | None = None,
    http_get_clima=None,
    http_post_llm=None,
    http_post_telegram=None,
) -> dict:
    cfg = config or cargar_configuracion()
    modo_dry = (not cfg.tiene_telegram) if dry_run is None else dry_run
    ruta_log = ruta_log or RUTA_LOG_AGENTE

    res_motor = motor.ejecutar_motor(
        modo=modo, fecha_historica=fecha_historica, escenario=escenario, hora_ref=hora_ref,
        lluvia_personalizada=lluvia_personalizada, usar_dedup=False,
        ruta_log=ruta_log.parent / "motor_alertas.jsonl", http_get=http_get_clima,
    )
    ref = res_motor["timestamp_referencia"]
    simulacion = res_motor["fuente_clima"] != "open-meteo"

    # Memoria: la misma regla del Módulo 2, con archivo distinto para vivo y simulación.
    ruta_mem = ruta_mem or ruta_memoria(simulacion)
    if limpiar_memoria and ruta_mem.exists():
        ruta_mem.unlink()
    memoria = cargar_memoria(ruta_mem) if usar_memoria else {}
    dedup = evaluar_deduplicacion(res_motor["alertas_emitidas"], memoria, pd.Timestamp(ref), cfg.ventana_memoria_horas)
    por_enviar = [a.to_dict() for a in dedup.emitidas]
    suprimidas = [a.zona for a, _ in dedup.suprimidas]

    def enviar(texto: str) -> object:
        return enviar_mensaje_telegram(texto, cfg.telegram_bot_token, cfg.telegram_chat_id,
                                       dry_run=modo_dry, http_post=http_post_telegram)

    notificaciones: list[NotificacionEmitida] = []
    confirmadas: set[str] = set()
    individuales, restantes = agrupar_alertas_antifatiga(por_enviar, cfg.max_alertas_individuales)

    for alerta in individuales:
        frases, meta, motivos = redactar_frases(alerta, ref, cfg, http_post=http_post_llm, usar_llm=usar_llm)
        texto = renderizar_mensaje(alerta, frases, ref, simulacion=simulacion)
        tg = enviar(texto)
        notificaciones.append(NotificacionEmitida((alerta["zona"],), "individual", texto, meta, tg,
                                                  True, motivos))
        if tg.enviado:
            confirmadas.add(alerta["zona"])

    if restantes:  # lista de cifras: la plantilla basta y no suma espera ni costo
        texto = renderizar_consolidado(restantes, ref, simulacion=simulacion)
        tg = enviar(texto)
        notificaciones.append(NotificacionEmitida(tuple(a["zona"] for a in restantes), "consolidada", texto,
                                                  SIN_LLM, tg, True, ()))
        if tg.enviado:
            confirmadas.update(a["zona"] for a in restantes)

    if not res_motor["alertas_emitidas"] and confirmar_sin_riesgo:
        texto = renderizar_sin_riesgo(res_motor["resumen_ciudad"], ref, minutos_proxima_revision, simulacion=simulacion)
        notificaciones.append(NotificacionEmitida((), "sin_riesgo", texto, SIN_LLM, enviar(texto), True, ()))

    # Solo se recuerda lo que Telegram confirmó: si un envío falla, la próxima corrida lo reintenta.
    # Las zonas suprimidas sí se guardan: su evento sigue activo y eso renueva la ventana.
    if usar_memoria:
        no_confirmadas = {a["zona"] for a in por_enviar} - confirmadas
        nuevo = {z: r for z, r in dedup.nuevo_estado.items() if z not in no_confirmadas}
        nuevo.update({z: memoria[z] for z in no_confirmadas if z in memoria})
        if nuevo or ruta_mem.exists():
            guardar_memoria(nuevo, ruta_mem)

    _registrar_log(ruta_log, res_motor, notificaciones, suprimidas)
    return {
        "timestamp_referencia": ref,
        "fuente_clima": res_motor["fuente_clima"],
        "simulacion": simulacion,
        "dry_run": modo_dry,
        "resumen_ciudad": res_motor["resumen_ciudad"],
        "suprimidas_memoria": suprimidas,
        "costo_total_usd": round(sum(n.llm.costo_estimado_usd for n in notificaciones), 6),
        "notificaciones": [n.to_dict() for n in notificaciones],
    }


def imprimir_salida(resultado: dict) -> None:
    r = resultado["resumen_ciudad"]
    print(f"[Agente Rappi Monterrey | {resultado['timestamp_referencia']} | fuente={resultado['fuente_clima']} | "
          f"dry_run={resultado['dry_run']} | lluvia_max_3h={r['lluvia_max_3h_mm']:.1f} mm/h | "
          f"costo_llm=${resultado['costo_total_usd']:.5f} USD]")
    if resultado["suprimidas_memoria"]:
        print(f"Ya avisadas (memoria): {', '.join(resultado['suprimidas_memoria'])}")
    if not resultado["notificaciones"]:
        print("Sin alertas nuevas en las próximas 3 horas.")
    for i, n in enumerate(resultado["notificaciones"], 1):
        llm = n["llm"]
        detalle = f"{llm['modelo']} {llm['latencia_ms']} ms ${llm['costo_estimado_usd']:.5f}" if llm["modo_redaccion"] == "llm" else "plantilla"
        print(f"\n--- {i}/{len(resultado['notificaciones'])} {n['tipo_notificacion']} | redacción: {detalle} | "
              f"telegram: {n['telegram']['modo_envio']} {n['telegram'].get('message_id') or ''}".rstrip())
        if n["motivos_validacion"]:
            print(f"    (LLM descartado: {'; '.join(n['motivos_validacion'])})")
        print(n["mensaje"])


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    p = argparse.ArgumentParser(description="Agente de alertas a Telegram (Módulo 3)")
    p.add_argument("--demo", action="store_true", help="Tormenta simulada (escenario tormenta_pico)")
    p.add_argument("--escenario", choices=sorted(ESCENARIOS_SIMULACION), default=None, help="Escenario simulado")
    p.add_argument("--hora-ref", default=None, help='Hora simulada "YYYY-MM-DD HH:MM"')
    p.add_argument("--lluvia", default=None, help='Lluvia manual t+1,t+2,t+3: "Santiago=5.4,7.2,6.1;Centro=0,2.5,0"')
    p.add_argument("--fecha-historica", default=None, help='Reproduce una hora del dataset: "2024-03-08 11:00"')
    p.add_argument("--resumen-diario", default=None, help="Resumen del día YYYY-MM-DD")
    p.add_argument("--verificar-telegram", action="store_true", help="Comprueba el token y lista chats")
    p.add_argument("--verificar-llm", action="store_true", help="Hace una llamada mínima al LLM")
    p.add_argument("--dry-run", action="store_true", default=None, help="Vista previa sin enviar (es lo predeterminado; se mantiene por claridad)")
    p.add_argument("--enviar", action="store_true", help="Envía a Telegram (falla si faltan credenciales)")
    p.add_argument("--sin-llm", action="store_true", help="Redacta solo con plantilla")
    p.add_argument("--sin-memoria", action="store_true", help="Ignora la memoria de envíos")
    p.add_argument("--limpiar-memoria", action="store_true", help="Borra la memoria antes de correr")
    p.add_argument("--confirmar-sin-riesgo", action="store_true", help="Si no hay alertas, envía un 'sin riesgo'")
    p.add_argument("--cada-min", type=int, default=0, help="Repite cada N minutos (Ctrl+C para salir)")
    p.add_argument("--json", action="store_true", dest="como_json", help="Salida JSON completa")
    args = p.parse_args()
    cfg = cargar_configuracion()

    if args.verificar_llm:
        info = verificar_conexion_llm(cfg)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0 if info.get("ok") else 1

    if args.verificar_telegram:
        try:
            print(json.dumps(verificar_conexion_bot(cfg.telegram_bot_token), ensure_ascii=False, indent=2))
            return 0
        except (ErrorTelegramAPI, urllib.error.HTTPError) as exc:
            print(f"ERROR TELEGRAM: {exc}. TELEGRAM_BOT_TOKEN debe tener la forma <número>:<clave>, "
                  "tal como lo entrega @BotFather.", file=sys.stderr)
            return 1

    dry_run = not args.enviar  # desde la CLI solo se envía a Telegram con --enviar; si no, vista previa
    if args.enviar and not cfg.tiene_telegram:
        print("ERROR: --enviar exige TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID en .env", file=sys.stderr)
        return 1

    if args.resumen_diario:
        try:
            texto = generar_resumen_real_vs_proyectado(args.resumen_diario)
        except ValueError:
            texto = generar_resumen_desde_logs(args.resumen_diario)
        tg = enviar_mensaje_telegram(texto, cfg.telegram_bot_token, cfg.telegram_chat_id,
                                     dry_run=dry_run)
        print(f"[Resumen diario | telegram: {tg.modo_envio}]\n{texto}")
        return 0

    simulado = args.demo or args.escenario or args.lluvia or args.hora_ref
    parametros = dict(
        modo="demo" if simulado else "vivo", fecha_historica=args.fecha_historica, escenario=args.escenario,
        hora_ref=args.hora_ref, lluvia_personalizada=args.lluvia, dry_run=dry_run, usar_llm=not args.sin_llm,
        usar_memoria=not args.sin_memoria, confirmar_sin_riesgo=args.confirmar_sin_riesgo,
        minutos_proxima_revision=args.cada_min or 30, config=cfg,
    )
    limpiar = args.limpiar_memoria
    while True:
        try:
            resultado = ejecutar_agente(limpiar_memoria=limpiar, **parametros)
            print(json.dumps(resultado, ensure_ascii=False, indent=2) if args.como_json else "", end="")
            if not args.como_json:
                imprimir_salida(resultado)
        except Exception as exc:  # noqa: BLE001  en el bucle, una corrida fallida no detiene el monitoreo
            if not args.cada_min:
                raise
            logger.error("Corrida fallida, se reintenta en %s min: %s", args.cada_min, exc)
        if not args.cada_min:
            return 0
        limpiar = False
        try:
            time.sleep(args.cada_min * 60)
        except KeyboardInterrupt:
            print("\nMonitoreo detenido.")
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
