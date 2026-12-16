"""Consola de gestión y simulación operacional end-to-end (Módulos 1, 2 y 3).

Permite inspeccionar el estado operativo, limpiar memoria/cooldown entre turnos,
probar escenarios individuales y simular un ciclo completo de 5 etapas.

Uso desde `repository/`:
    python simulador_operacion.py estado
    python simulador_operacion.py limpiar
    python simulador_operacion.py escenario --escenario tormenta_pico --dry-run
    python simulador_operacion.py ciclo --dry-run --sin-llm
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import tempfile
from pathlib import Path

import pandas as pd

REPO_DIR = Path(__file__).resolve().parent
MODULO2_DIR = REPO_DIR / "modulo2_motor_alertas"
MODULO2_SRC = MODULO2_DIR / "src"
MODULO3_DIR = REPO_DIR / "modulo3_agente_telegram"
MODULO3_SRC = MODULO3_DIR / "src"

for ruta in (str(MODULO2_DIR), str(MODULO2_SRC), str(MODULO3_DIR), str(MODULO3_SRC)):
    if ruta not in sys.path:
        sys.path.insert(0, ruta)

import agente  # noqa: E402
import motor  # noqa: E402
from clima import ESCENARIOS_SIMULACION  # noqa: E402
from config import RUTA_ENV_DEFAULT, cargar_configuracion  # noqa: E402
from deduplicacion import RUTA_ESTADO_DEFAULT as RUTA_ESTADO_MOTOR_DEFAULT  # noqa: E402
from memoria_y_resumen import (  # noqa: E402
    RUTA_MEMORIA_DEFAULT,
    actualizar_memoria_envios,
    cargar_memoria,
    generar_resumen_diario_logs,
    guardar_memoria,
)
from telegram_client import enviar_mensaje_telegram  # noqa: E402


def _leer_jsonl(ruta: Path) -> list[dict]:
    if not ruta.exists():
        return []
    registros: list[dict] = []
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        if linea.strip():
            try:
                registros.append(json.loads(linea))
            except json.JSONDecodeError:
                continue
    return registros


def obtener_estado_operacion(
    ruta_env: Path | None = None,
    ruta_estado_motor: Path | None = None,
    ruta_memoria_agente: Path | None = None,
    ruta_log_motor: Path | None = None,
    ruta_log_agente: Path | None = None,
) -> dict:
    """Inspecciona configuración (.env), zonas en cooldown y auditoría JSONL."""
    env_path = ruta_env or RUTA_ENV_DEFAULT
    estado_motor_path = ruta_estado_motor or RUTA_ESTADO_MOTOR_DEFAULT
    mem_agente_path = ruta_memoria_agente or RUTA_MEMORIA_DEFAULT
    log_motor_path = ruta_log_motor or (REPO_DIR / "logs" / "motor_alertas.jsonl")
    log_agente_path = ruta_log_agente or (REPO_DIR / "logs" / "agente_telegram.jsonl")

    cfg = cargar_configuracion(ruta_env=env_path)
    estado_motor = cargar_memoria(estado_motor_path)
    memoria_agente = cargar_memoria(mem_agente_path)
    logs_motor = _leer_jsonl(log_motor_path)
    logs_agente = _leer_jsonl(log_agente_path)

    notifs_totales = sum(len(r.get("notificaciones", [])) for r in logs_agente)
    costo_total_usd = round(sum(float(r.get("costo_total_usd", 0.0)) for r in logs_agente), 6)

    return {
        "configuracion": {
            "env_existe": env_path.exists(),
            "open_meteo_listo": True,
            "llm_configurado": cfg.tiene_llm,
            "llm_proveedor": cfg.llm_provider or "fallback_determinista",
            "llm_modelo": cfg.llm_model or "plantilla_v1",
            "telegram_configurado": cfg.tiene_telegram,
            "modo_envio_default": "telegram_api" if cfg.tiene_telegram else "dry_run",
            "cooldown_horas": cfg.ventana_memoria_horas,
            "max_alertas_individuales": cfg.max_alertas_individuales,
        },
        "memoria": {
            "motor_zonas_activas": sorted(estado_motor.keys()),
            "motor_detalle": estado_motor,
            "agente_zonas_activas": sorted(memoria_agente.keys()),
            "agente_detalle": memoria_agente,
        },
        "auditoria": {
            "corridas_motor": len(logs_motor),
            "corridas_agente": len(logs_agente),
            "notificaciones_emitidas": notifs_totales,
            "costo_acumulado_usd": costo_total_usd,
        },
    }


def limpiar_operacion(
    incluye_logs: bool = False,
    ruta_estado_motor: Path | None = None,
    ruta_memoria_agente: Path | None = None,
    ruta_log_motor: Path | None = None,
    ruta_log_agente: Path | None = None,
) -> dict:
    """Reinicia archivos de estado/memoria (y opcionalmente bitácoras JSONL)."""
    objetivos = [
        ruta_estado_motor or RUTA_ESTADO_MOTOR_DEFAULT,
        ruta_memoria_agente or RUTA_MEMORIA_DEFAULT,
    ]
    if incluye_logs:
        objetivos.extend([
            ruta_log_motor or (REPO_DIR / "logs" / "motor_alertas.jsonl"),
            ruta_log_agente or (REPO_DIR / "logs" / "agente_telegram.jsonl"),
        ])

    eliminados: list[str] = []
    for ruta in objetivos:
        if ruta.exists():
            ruta.unlink()
            eliminados.append(str(ruta))
    return {"archivos_eliminados": eliminados}


def ejecutar_escenario_operacion(
    escenario: str = "frente_sur",
    hora_ref: str | None = None,
    lluvia_personalizada: str | dict | None = None,
    dry_run: bool = True,
    usar_llm: bool = True,
    usar_memoria: bool = False,
    limpiar_memoria: bool = False,
) -> dict:
    """Ejecuta Motor (M2) + Agente (M3) sobre un escenario simulado o lluvia manual."""
    res_motor = motor.ejecutar_motor(
        modo="demo",
        escenario=escenario,
        hora_ref=hora_ref,
        lluvia_personalizada=lluvia_personalizada,
        usar_dedup=False,
    )
    res_agente = agente.ejecutar_agente(
        modo="demo",
        escenario=escenario,
        hora_ref=hora_ref,
        lluvia_personalizada=lluvia_personalizada,
        dry_run=dry_run,
        usar_llm=usar_llm,
        usar_memoria=usar_memoria,
        limpiar_memoria=limpiar_memoria,
    )
    return {"motor": res_motor, "agente": res_agente}


def simular_ciclo_operacional(
    fecha_base: str = "2026-12-15",
    dry_run: bool = True,
    usar_llm: bool = False,
    ruta_memoria: Path | None = None,
    ruta_log: Path | None = None,
    config=None,
    http_post_llm=None,
    http_post_telegram=None,
) -> dict:
    """Simula cronológicamente 5 etapas de un día completo de operación en Monterrey."""
    cfg = config or cargar_configuracion()

    def _correr_con_rutas(mem_path: Path, log_path: Path) -> dict:
        if mem_path.exists():
            mem_path.unlink()
        if log_path.exists():
            log_path.unlink()

        # Lluvia concentrada a las 13:00 h (en t+3 desde 10:00, t+2 desde 11:00, t+1 desde 12:00)
        lluvia_etapa1 = {
            "Santiago": {3: 6.2},
            "Carretera Nacional": {3: 6.2},
        }
        lluvia_etapa2 = {
            "Santiago": {2: 6.2},
            "Carretera Nacional": {2: 6.2},
            "Santa Catarina": {2: 1.0},
            "San Pedro": {2: 5.5},
            "Centro": {2: 5.4},
        }
        lluvia_etapa3 = dict(lluvia_etapa2)
        lluvia_etapa4 = {
            "Santiago": {1: 6.2},
            "Carretera Nacional": {1: 6.2},
            "Santa Catarina": {1: 9.5},  # Intensifica severamente de 1.0 (ALTO) a 9.5 mm/hr (CRÍTICO)
            "San Pedro": {1: 5.5},
            "Centro": {1: 5.4},
        }

        definicion_etapas = [
            ("1. Pre-alerta temprana (3h)", f"{fecha_base} 10:00", lluvia_etapa1),
            ("2. Entrada a pico + Anti-fatiga", f"{fecha_base} 11:00", lluvia_etapa2),
            ("3. Bloqueo por memoria (30 min)", f"{fecha_base} 11:30", lluvia_etapa3),
            ("4. Escalamiento selectivo", f"{fecha_base} 12:00", lluvia_etapa4),
        ]

        etapas: list[dict] = []
        for nombre, ts_ref, mapa_lluvia in definicion_etapas:
            res = agente.ejecutar_agente(
                modo="demo",
                hora_ref=ts_ref,
                lluvia_personalizada=mapa_lluvia,
                dry_run=dry_run,
                usar_llm=usar_llm,
                usar_memoria=True,
                config=cfg,
                ruta_memoria=mem_path,
                ruta_log=log_path,
                http_post_llm=http_post_llm,
                http_post_telegram=http_post_telegram,
            )
            if dry_run and res["notificaciones"]:
                zonas_notif = {z for n in res["notificaciones"] for z in n["alerta_zonas"]}
                alertas_sim = [
                    a for a in motor.ejecutar_motor(
                        modo="demo",
                        hora_ref=ts_ref,
                        lluvia_personalizada=mapa_lluvia,
                        usar_dedup=False,
                    )["alertas_emitidas"]
                    if a["zona"] in zonas_notif
                ]
                mem_actual = cargar_memoria(mem_path)
                mem_nueva = actualizar_memoria_envios(
                    mem_actual,
                    alertas_sim,
                    pd.Timestamp(res["timestamp_referencia"]),
                    ventana_horas=cfg.ventana_memoria_horas,
                )
                guardar_memoria(mem_nueva, mem_path)
            etapas.append({
                "etapa": nombre,
                "timestamp": res["timestamp_referencia"],
                "notificaciones_enviadas": len(res["notificaciones"]),
                "tipos": [n["tipo_notificacion"] for n in res["notificaciones"]],
                "suprimidas_memoria": res["suprimidas_memoria"],
                "costo_usd": res["costo_total_usd"],
                "resultado": res,
            })

        resumen_texto = generar_resumen_diario_logs(fecha_base, ruta_log_agente=log_path)
        tg_resumen = enviar_mensaje_telegram(
            resumen_texto,
            cfg.telegram_bot_token,
            cfg.telegram_chat_id,
            dry_run=dry_run,
            http_post=http_post_telegram,
        )
        etapa_cierre = {
            "etapa": "5. Resumen diario de cierre",
            "timestamp": f"{fecha_base} 23:00",
            "notificaciones_enviadas": 1,
            "tipos": ["resumen_diario"],
            "suprimidas_memoria": [],
            "costo_usd": 0.0,
            "resumen_texto": resumen_texto,
            "telegram": tg_resumen.to_dict(),
        }
        etapas.append(etapa_cierre)

        return {
            "fecha_simulacion": fecha_base,
            "dry_run": dry_run,
            "usar_llm": usar_llm,
            "etapas": etapas,
            "totales": {
                "notificaciones_totales": sum(e["notificaciones_enviadas"] for e in etapas),
                "suprimidas_totales": sum(len(e["suprimidas_memoria"]) for e in etapas),
                "costo_total_usd": round(sum(e["costo_usd"] for e in etapas), 6),
            },
        }

    if ruta_memoria is not None and ruta_log is not None:
        return _correr_con_rutas(ruta_memoria, ruta_log)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        return _correr_con_rutas(
            ruta_memoria or (tmp / "memoria_ciclo.json"),
            ruta_log or (tmp / "ciclo_agente.jsonl"),
        )


def _imprimir_estado(estado: dict) -> None:
    c = estado["configuracion"]
    m = estado["memoria"]
    a = estado["auditoria"]
    print("=== Estado Operacional (Rappi Monterrey) ===")
    print(f"• .env configurado: {'Sí' if c['env_existe'] else 'No (modo local / dry-run)'}")
    print(f"• Open-Meteo (M2): {'Listo' if c['open_meteo_listo'] else 'No'} | Cooldown: {c['cooldown_horas']}h | Top individuales: {c['max_alertas_individuales']}")
    print(f"• LLM (M3): {'Activo' if c['llm_configurado'] else 'Fallback determinista'} ({c['llm_proveedor']} / {c['llm_modelo']})")
    print(f"• Telegram (M3): {'Conectado' if c['telegram_configurado'] else 'Sin credenciales'} (default={c['modo_envio_default']})")
    print(f"• Memoria Motor M2 ({len(m['motor_zonas_activas'])} zonas): {', '.join(m['motor_zonas_activas']) or 'Vacía'}")
    print(f"• Memoria Agente M3 ({len(m['agente_zonas_activas'])} zonas): {', '.join(m['agente_zonas_activas']) or 'Vacía'}")
    print(
        f"• Auditoría JSONL: {a['corridas_motor']} corridas motor | {a['corridas_agente']} corridas agente | "
        f"{a['notificaciones_emitidas']} notificaciones | costo LLM ${a['costo_acumulado_usd']:.6f} USD"
    )


def _imprimir_ciclo(ciclo: dict) -> None:
    print(f"=== Simulación de Ciclo Operacional ({ciclo['fecha_simulacion']} | dry_run={ciclo['dry_run']}) ===")
    for e in ciclo["etapas"]:
        sup = f", suprimidas={len(e['suprimidas_memoria'])}" if e["suprimidas_memoria"] else ""
        print(
            f"\n[{e['timestamp']}] {e['etapa']} -> envíos={e['notificaciones_enviadas']} "
            f"({', '.join(e['tipos']) or 'ninguno'}{sup})"
        )
        if "resumen_texto" in e:
            print(e["resumen_texto"])
        else:
            for idx, n in enumerate(e["resultado"]["notificaciones"], 1):
                print(f"  ({idx}) [{n['tipo_notificacion']}] {n['mensaje'].splitlines()[0]}")
    tot = ciclo["totales"]
    print(
        f"\nTotales del ciclo: {tot['notificaciones_totales']} notificaciones enviadas, "
        f"{tot['suprimidas_totales']} supresiones anti-spam, costo LLM=${tot['costo_total_usd']:.6f} USD."
    )


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    parser = argparse.ArgumentParser(description="Consola de gestión y simulación operacional (M1–M3)")
    sub = parser.add_subparsers(dest="comando", required=True)

    p_estado = sub.add_parser("estado", help="Muestra configuración, memoria activa y métricas de logs")
    p_estado.add_argument("--json", action="store_true", dest="como_json")

    p_limpiar = sub.add_parser("limpiar", help="Limpia memoria/cooldown de alertas")
    p_limpiar.add_argument("--incluye-logs", action="store_true", help="Elimina también logs/*.jsonl")

    p_esc = sub.add_parser("escenario", help="Ejecuta Motor M2 + Agente M3 sobre un escenario simulado")
    p_esc.add_argument("--escenario", choices=sorted(ESCENARIOS_SIMULACION), default="frente_sur")
    p_esc.add_argument("--hora-ref", type=str, default=None)
    p_esc.add_argument("--lluvia", type=str, default=None)
    p_esc.add_argument("--enviar", action="store_true", help="Envía mensajes reales a Telegram")
    p_esc.add_argument("--dry-run", action="store_true", help="Fuerza vista previa sin envío a Telegram")
    p_esc.add_argument("--sin-llm", action="store_true")

    p_ciclo = sub.add_parser("ciclo", help="Simula 5 etapas cronológicas de un día de operación")
    p_ciclo.add_argument("--fecha", type=str, default="2026-12-15")
    p_ciclo.add_argument("--enviar", action="store_true", help="Envía cada etapa en vivo a Telegram")
    p_ciclo.add_argument("--dry-run", action="store_true", help="Fuerza vista previa local")
    p_ciclo.add_argument("--usar-llm", action="store_true", help="Usa el LLM configurado en .env")
    p_ciclo.add_argument("--sin-llm", action="store_true", help="Usa plantillas deterministas ($0)")
    p_ciclo.add_argument("--json", action="store_true", dest="como_json")

    args = parser.parse_args()

    if args.comando == "estado":
        est = obtener_estado_operacion()
        print(json.dumps(est, ensure_ascii=False, indent=2) if args.como_json else "")
        if not args.como_json:
            _imprimir_estado(est)
        return 0

    if args.comando == "limpiar":
        res = limpiar_operacion(incluye_logs=args.incluye_logs)
        print(f"Archivos eliminados: {len(res['archivos_eliminados'])}")
        for a in res["archivos_eliminados"]:
            print(f" - {a}")
        return 0

    if args.comando == "escenario":
        dry = False if args.enviar else True
        res = ejecutar_escenario_operacion(
            escenario=args.escenario,
            hora_ref=args.hora_ref,
            lluvia_personalizada=args.lluvia,
            dry_run=dry,
            usar_llm=not args.sin_llm,
        )
        print("=== Salida Motor (Módulo 2) ===")
        motor.imprimir_reporte(res["motor"])
        print("\n=== Salida Agente Telegram (Módulo 3) ===")
        agente.imprimir_salida_agente(res["agente"])
        return 0

    if args.comando == "ciclo":
        dry = False if args.enviar else True
        usar_llm = args.usar_llm and not args.sin_llm
        res = simular_ciclo_operacional(fecha_base=args.fecha, dry_run=dry, usar_llm=usar_llm)
        if args.como_json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            _imprimir_ciclo(res)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
