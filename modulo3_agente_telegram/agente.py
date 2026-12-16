"""Agente AI con notificaciones a Telegram (Módulo 3 — Orquestador End-to-End).

Uso desde la raíz del repositorio (`repository/`):
    python modulo3_agente_telegram/agente.py --demo --dry-run
    python modulo3_agente_telegram/agente.py --demo
    python modulo3_agente_telegram/agente.py --fecha-historica "2024-03-08 11:00" --dry-run
    python modulo3_agente_telegram/agente.py --resumen-diario "2024-03-08" --dry-run
    python modulo3_agente_telegram/agente.py --verificar-telegram
"""

from __future__ import annotations

import argparse
import urllib.error
import json
import logging
import sys
from pathlib import Path

import pandas as pd

MODULO3_DIR = Path(__file__).resolve().parent
REPO_DIR = MODULO3_DIR.parent
MODULO3_SRC = MODULO3_DIR / "src"
MODULO2_DIR = REPO_DIR / "modulo2_motor_alertas"

for ruta in (str(MODULO3_SRC), str(MODULO2_DIR)):
    if ruta not in sys.path:
        sys.path.insert(0, ruta)

import motor  # noqa: E402
from clima import ESCENARIOS_SIMULACION  # noqa: E402
from config import ConfigAgente, cargar_configuracion  # noqa: E402
from llm import redactar_alerta_con_respaldo, redactar_consolidado_con_respaldo, verificar_conexion_llm  # noqa: E402
from memoria_y_resumen import (  # noqa: E402
    RUTA_MEMORIA_DEFAULT,
    actualizar_memoria_envios,
    agrupar_alertas_antifatiga,
    cargar_memoria,
    filtrar_memoria_envios,
    generar_resumen_diario_historico,
    generar_resumen_diario_logs,
    guardar_memoria,
)
from modelos_agente import NotificacionEmitida, RespuestaLLM  # noqa: E402
from telegram_client import ErrorTelegramAPI, enviar_mensaje_telegram, verificar_conexion_bot  # noqa: E402

RUTA_LOG_AGENTE = REPO_DIR / "logs" / "agente_telegram.jsonl"
logger = logging.getLogger("rappi.modulo3.agente")


def _registrar_log_agente(
    ruta_log: Path,
    resultado_motor: dict,
    notificaciones: list[NotificacionEmitida],
    suprimidas_memoria: list[dict],
) -> None:
    ruta_log.parent.mkdir(parents=True, exist_ok=True)
    costo_total = round(sum(n.llm.costo_estimado_usd for n in notificaciones), 6)
    entrada = {
        "timestamp_referencia": resultado_motor["timestamp_referencia"],
        "fuente_clima": resultado_motor["fuente_clima"],
        "alertas_motor": len(resultado_motor["alertas_emitidas"]),
        "suprimidas_memoria": [a["zona"] for a in suprimidas_memoria],
        "costo_total_usd": costo_total,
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
    config: ConfigAgente | None = None,
    ruta_memoria: Path | None = None,
    ruta_estado_motor: Path | None = None,
    ruta_log: Path | None = None,
    http_get_clima=None,
    http_post_llm=None,
    http_post_telegram=None,
) -> dict:
    """Pipeline completo: Motor (M2) -> Memoria/Anti-Fatiga -> LLM+Guardrail -> Telegram."""
    cfg = config or cargar_configuracion()
    modo_dry = (not cfg.tiene_telegram) if dry_run is None else dry_run
    ruta_mem = ruta_memoria or RUTA_MEMORIA_DEFAULT
    ruta_log_agente = ruta_log or RUTA_LOG_AGENTE

    if limpiar_memoria and ruta_mem.exists():
        ruta_mem.unlink()

    res_motor = motor.ejecutar_motor(
        modo=modo,
        fecha_historica=fecha_historica,
        escenario=escenario,
        hora_ref=hora_ref,
        lluvia_personalizada=lluvia_personalizada,
        usar_dedup=False,  # El agente gestiona memoria de envíos confirmados en Telegram
        ruta_estado=ruta_estado_motor,
        ruta_log=ruta_log_agente.parent / "motor_alertas.jsonl",
        http_get=http_get_clima,
    )

    ref_ts = pd.Timestamp(res_motor["timestamp_referencia"])
    alertas_motor = res_motor["alertas_emitidas"]

    if usar_memoria:
        memoria_actual = cargar_memoria(ruta_mem)
        alertas_enviar, suprimidas_memoria = filtrar_memoria_envios(
            alertas_motor, memoria_actual, ref_ts, ventana_horas=cfg.ventana_memoria_horas
        )
    else:
        memoria_actual = {}
        alertas_enviar, suprimidas_memoria = [dict(a) for a in alertas_motor], []

    individuales, restantes = agrupar_alertas_antifatiga(
        alertas_enviar, max_individuales=cfg.max_alertas_individuales
    )

    notificaciones: list[NotificacionEmitida] = []
    alertas_confirmadas: list[dict] = []

    for alerta in individuales:
        texto, resp_llm, valido, motivos = redactar_alerta_con_respaldo(
            alerta, cfg, http_post=http_post_llm, usar_llm=usar_llm
        )
        res_tg = enviar_mensaje_telegram(
            texto, cfg.telegram_bot_token, cfg.telegram_chat_id,
            dry_run=modo_dry, http_post=http_post_telegram,
        )
        notificaciones.append(NotificacionEmitida(
            alerta_zonas=(alerta["zona"],),
            tipo_notificacion="individual",
            mensaje=texto,
            llm=resp_llm,
            telegram=res_tg,
            validacion_ok=valido,
            motivos_validacion=motivos,
        ))
        if res_tg.enviado:
            alertas_confirmadas.append(alerta)

    if restantes:
        texto_cons, resp_llm, valido, motivos = redactar_consolidado_con_respaldo(
            restantes, res_motor["timestamp_referencia"], cfg, http_post=http_post_llm, usar_llm=usar_llm
        )
        res_tg = enviar_mensaje_telegram(
            texto_cons, cfg.telegram_bot_token, cfg.telegram_chat_id,
            dry_run=modo_dry, http_post=http_post_telegram,
        )
        notificaciones.append(NotificacionEmitida(
            alerta_zonas=tuple(a["zona"] for a in restantes),
            tipo_notificacion="consolidada",
            mensaje=texto_cons,
            llm=resp_llm,
            telegram=res_tg,
            validacion_ok=valido,
            motivos_validacion=motivos,
        ))
        if res_tg.enviado:
            alertas_confirmadas.extend(restantes)

    if usar_memoria and alertas_confirmadas:
        nueva_mem = actualizar_memoria_envios(
            memoria_actual, alertas_confirmadas, ref_ts, ventana_horas=cfg.ventana_memoria_horas
        )
        guardar_memoria(nueva_mem, ruta_mem)

    _registrar_log_agente(ruta_log_agente, res_motor, notificaciones, suprimidas_memoria)

    return {
        "timestamp_referencia": res_motor["timestamp_referencia"],
        "fuente_clima": res_motor["fuente_clima"],
        "dry_run": modo_dry,
        "resumen_ciudad": res_motor["resumen_ciudad"],
        "suprimidas_memoria": [a["zona"] for a in suprimidas_memoria],
        "costo_total_usd": round(sum(n.llm.costo_estimado_usd for n in notificaciones), 6),
        "notificaciones": [n.to_dict() for n in notificaciones],
    }


def imprimir_salida_agente(resultado: dict) -> None:
    resumen = resultado["resumen_ciudad"]
    print(
        f"[Agente Rappi Monterrey | {resultado['timestamp_referencia']} | "
        f"fuente={resultado['fuente_clima']} | dry_run={resultado['dry_run']} | "
        f"lluvia_max_3h={resumen['lluvia_max_3h_mm']:.1f} mm/hr | "
        f"costo_llm=${resultado['costo_total_usd']:.6f} USD]"
    )
    notifs = resultado["notificaciones"]
    if not notifs:
        if resultado["suprimidas_memoria"]:
            print(f"Sin envíos nuevos (suprimidas por memoria: {', '.join(resultado['suprimidas_memoria'])}).")
        else:
            print("Sin alertas operacionales para notificar en las próximas 3 horas.")
        return

    for idx, n in enumerate(notifs, 1):
        print(f"\n--- Notificación {idx}/{len(notifs)} ({n['tipo_notificacion']} | modo={n['llm']['modo_redaccion']} | tg={n['telegram']['modo_envio']}) ---")
        print(n["mensaje"])


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    parser = argparse.ArgumentParser(description="Agente AI con notificaciones Telegram (Módulo 3)")
    parser.add_argument("--demo", action="store_true", help="Escenario demostrativo de tormenta")
    parser.add_argument(
        "--escenario",
        type=str,
        choices=sorted(ESCENARIOS_SIMULACION),
        default=None,
        help="Escenario predefinido de simulación operativa",
    )
    parser.add_argument("--hora-ref", type=str, default=None, help='Hora de referencia simulada ("YYYY-MM-DD HH:MM")')
    parser.add_argument("--lluvia", type=str, default=None, help='Inyección manual ("Santiago=5.4,7.2,6.1;Centro=0,2.5,0")')
    parser.add_argument("--fecha-historica", type=str, default=None, help='Backtesting (ej. "2024-03-08 11:00")')
    parser.add_argument("--resumen-diario", type=str, default=None, help='Genera resumen diario para fecha YYYY-MM-DD')
    parser.add_argument("--verificar-telegram", action="store_true", help="Verifica bot token y lista chat_id detectados")
    parser.add_argument("--verificar-llm", action="store_true", help="Verifica conexión con el LLM local o cloud configurado")
    parser.add_argument("--dry-run", action="store_true", default=None, help="No envía a Telegram, imprime vista previa")
    parser.add_argument("--enviar", action="store_true", help="Exige envío real a Telegram (falla si faltan credenciales)")
    parser.add_argument("--sin-llm", action="store_true", help="Usa plantilla determinista sin consultar LLM")
    parser.add_argument("--sin-memoria", action="store_true", help="Ignora memoria de envíos previos")
    parser.add_argument("--limpiar-memoria", action="store_true", help="Reinicia memoria antes de ejecutar")
    parser.add_argument("--json", action="store_true", dest="como_json", help="Imprime salida JSON completa")
    args = parser.parse_args()

    cfg = cargar_configuracion()

    if args.verificar_llm:
        info_llm = verificar_conexion_llm(cfg)
        print(json.dumps(info_llm, ensure_ascii=False, indent=2))
        return 0 if info_llm.get("ok") else 1

    if args.verificar_telegram:
        try:
            info = verificar_conexion_bot(cfg.telegram_bot_token)
            print(json.dumps(info, ensure_ascii=False, indent=2))
            return 0
        except ErrorTelegramAPI as exc:
            print(f"ERROR TELEGRAM: {exc}", file=sys.stderr)
            return 1
        except urllib.error.HTTPError as exc:
            print(
                f"ERROR TELEGRAM: HTTP {exc.code}. Revisa TELEGRAM_BOT_TOKEN en .env: "
                "debe tener la forma <número>:<clave>, tal como lo entrega @BotFather.",
                file=sys.stderr,
            )
            return 1

    dry_run = False if args.enviar else args.dry_run

    if args.resumen_diario:
        try:
            texto = generar_resumen_diario_historico(args.resumen_diario)
        except ValueError:
            texto = generar_resumen_diario_logs(args.resumen_diario)
        modo_dry = (not cfg.tiene_telegram) if dry_run is None else dry_run
        tg = enviar_mensaje_telegram(texto, cfg.telegram_bot_token, cfg.telegram_chat_id, dry_run=modo_dry)
        print(f"[Resumen Diario | tg={tg.modo_envio}]\n{texto}")
        return 0

    usa_simulacion = args.demo or args.escenario is not None or args.lluvia is not None or args.hora_ref is not None
    modo = "demo" if usa_simulacion else "vivo"
    resultado = ejecutar_agente(
        modo=modo,
        fecha_historica=args.fecha_historica,
        escenario=args.escenario,
        hora_ref=args.hora_ref,
        lluvia_personalizada=args.lluvia,
        dry_run=dry_run,
        usar_llm=not args.sin_llm,
        usar_memoria=not args.sin_memoria,
        limpiar_memoria=args.limpiar_memoria,
        config=cfg,
    )
    if args.como_json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
    else:
        imprimir_salida_agente(resultado)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
