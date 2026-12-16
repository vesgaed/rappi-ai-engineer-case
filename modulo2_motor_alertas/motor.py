"""Script ejecutable del Motor de Alertas Tempranas (Módulo 2).

Uso desde la raíz del repositorio:
    python modulo2_motor_alertas/motor.py                                  # Open-Meteo en vivo
    python modulo2_motor_alertas/motor.py --demo                           # escenario demostrativo
    python modulo2_motor_alertas/motor.py --fecha-historica "2024-03-08 11:00"
    python modulo2_motor_alertas/motor.py --demo --json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

MODULO2_DIR = Path(__file__).resolve().parent
MODULO2_SRC = MODULO2_DIR / "src"
if str(MODULO2_SRC) not in sys.path:
    sys.path.insert(0, str(MODULO2_SRC))

from clima import (  # noqa: E402
    ESCENARIOS_SIMULACION,
    ErrorClimaAPI,
    obtener_pronostico_demo,
    obtener_pronostico_historico,
    obtener_pronostico_open_meteo,
)
from deduplicacion import filtrar_y_registrar_alertas  # noqa: E402
from reglas import cargar_referencias, evaluar_pronostico  # noqa: E402


ESCENARIO_DEMO = "tormenta_pico"   # escenario principal de la demo


def ejecutar_motor(
    modo: str = "vivo",
    fecha_historica: str | None = None,
    escenario: str | None = None,
    hora_ref: str | None = None,
    lluvia_personalizada: str | dict | None = None,
    ventana_dedup_horas: float = 3.0,
    usar_dedup: bool = True,
    limpiar_estado: bool = False,
    ruta_estado: Path | None = None,
    ruta_log: Path | None = None,
    http_get=None,
) -> dict:
    """Ejecuta el pipeline completo del Módulo 2 y devuelve un diccionario estructurado."""
    if fecha_historica is not None:
        pronostico, momento_ref = obtener_pronostico_historico(fecha_historica)
        fuente = f"historico ({fecha_historica})"
    elif modo == "demo" or escenario is not None or lluvia_personalizada is not None or hora_ref is not None:
        pronostico, momento_ref = obtener_pronostico_demo(
            momento_ref=hora_ref,
            escenario=escenario or ESCENARIO_DEMO,
            lluvia_personalizada=lluvia_personalizada,
        )
        fuente = str(pronostico["fuente"].iloc[0])
    elif modo == "vivo":
        pronostico, momento_ref = obtener_pronostico_open_meteo(http_get=http_get)
        fuente = "open-meteo"
    else:
        raise ValueError(f"Modo no reconocido: {modo}")

    refs = cargar_referencias()
    alertas_candidatas = evaluar_pronostico(pronostico, momento_ref, refs=refs)

    ref_hora = pd.Timestamp(momento_ref).floor("h")
    prox_3h = pronostico[
        (pronostico["timestamp"] >= ref_hora)
        & (pronostico["timestamp"] <= ref_hora + pd.Timedelta(hours=3))
    ]
    lluvia_max_3h = float(prox_3h["precipitation_mm"].max()) if not prox_3h.empty else 0.0
    zona_lluvia_max = str(prox_3h.loc[prox_3h["precipitation_mm"].idxmax(), "zone"]) if not prox_3h.empty else ""
    zonas_con_lluvia = int(prox_3h.loc[prox_3h["precipitation_mm"] >= 0.5, "zone"].nunique())

    emitidas, suprimidas = filtrar_y_registrar_alertas(
        alertas_candidatas,
        momento_ref=momento_ref,
        fuente_clima=fuente,
        zonas_evaluadas=int(pronostico["zone"].nunique()),
        ventana_horas=ventana_dedup_horas,
        usar_dedup=usar_dedup,
        limpiar_estado=limpiar_estado,
        ruta_estado=ruta_estado,
        ruta_log=ruta_log,
    )

    return {
        "timestamp_referencia": pd.Timestamp(momento_ref).strftime("%Y-%m-%d %H:%M"),
        "fuente_clima": fuente,
        "total_zonas_evaluadas": int(pronostico["zone"].nunique()),
        "resumen_ciudad": {
            "lluvia_max_3h_mm": round(lluvia_max_3h, 2),
            "zona_lluvia_max": zona_lluvia_max,
            "zonas_con_lluvia_efectiva": zonas_con_lluvia,
        },
        "alertas_emitidas": emitidas,
        "alertas_suprimidas": suprimidas,
    }


def formatear_alerta_texto(alerta: dict) -> str:
    """Formatea una alerta según la plantilla exacta del entregable 2c."""
    secundarias = ", ".join(alerta["zonas_secundarias"]) or "Ninguna"
    etiqueta_escalamiento = " [ESCALAMIENTO]" if alerta.get("es_escalamiento") else ""
    lineas = [
        f"Zona: {alerta['zona']}{etiqueta_escalamiento}",
        f"Precipitación esperada: {alerta['precipitacion_esperada_mm']:.1f} mm/hr {alerta['ventana_texto']}",
        f"Riesgo: {alerta['riesgo']} (ratio proyectado ~{alerta['ratio_proyectado']:.1f} basado en histórico)",
        f"Acción recomendada: {alerta['accion_recomendada']}",
        f"Zonas secundarias a monitorear: {secundarias}",
    ]
    return "\n".join(lineas)


def imprimir_reporte(resultado: dict) -> None:
    """Imprime un encabezado auditable y los bloques de alerta para Operations."""
    resumen = resultado["resumen_ciudad"]
    print(
        f"[Motor Rappi Monterrey | {resultado['timestamp_referencia']} | "
        f"fuente={resultado['fuente_clima']} | zonas={resultado['total_zonas_evaluadas']}/14 | "
        f"lluvia_max_3h={resumen['lluvia_max_3h_mm']:.1f} mm/hr]"
    )
    emitidas = resultado["alertas_emitidas"]
    suprimidas = resultado["alertas_suprimidas"]

    if not emitidas and not suprimidas:
        print("Sin alertas operacionales en las próximas 3 horas (condiciones dentro de umbral).")
        return

    if emitidas:
        print(f"Alertas emitidas: {len(emitidas)}\n")
        for idx, alerta in enumerate(emitidas):
            if idx > 0:
                print("-" * 60)
            print(formatear_alerta_texto(alerta))

    if suprimidas:
        zonas_sup = ", ".join(f"{a['zona']} ({a['riesgo']})" for a in suprimidas)
        print(f"\nAlertas suprimidas por deduplicación en ventana: {len(suprimidas)} -> {zonas_sup}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Motor de alertas tempranas con API de clima (Módulo 2)")
    parser.add_argument("--demo", action="store_true", help="Ejecuta escenario demostrativo de tormenta entrante")
    parser.add_argument(
        "--escenario",
        type=str,
        choices=sorted(ESCENARIOS_SIMULACION),
        default=None,
        help=f"Escenario simulado (con --demo sin escenario se usa {ESCENARIO_DEMO})",
    )
    parser.add_argument(
        "--hora-ref",
        type=str,
        default=None,
        help='Hora de referencia simulada ("YYYY-MM-DD HH:MM")',
    )
    parser.add_argument(
        "--lluvia",
        type=str,
        default=None,
        help='Inyección manual de lluvia ("Santiago=5.4,7.2,6.1;Centro=0,2.5,0")',
    )
    parser.add_argument(
        "--fecha-historica",
        type=str,
        default=None,
        help='Simula forecast desde una fecha/hora del dataset (ej. "2024-03-08 11:00")',
    )
    parser.add_argument("--json", action="store_true", dest="como_json", help="Imprime salida estructurada en JSON")
    parser.add_argument("--ventana-dedup", type=float, default=3.0, help="Ventana de deduplicación en horas (default: 3)")
    parser.add_argument("--sin-dedup", action="store_true", help="Desactiva el filtro de deduplicación")
    parser.add_argument("--limpiar-estado", action="store_true", help="Reinicia el estado de deduplicación antes de correr")
    args = parser.parse_args()

    usa_simulacion = args.demo or args.escenario is not None or args.lluvia is not None or args.hora_ref is not None
    modo = "demo" if usa_simulacion else "vivo"
    try:
        resultado = ejecutar_motor(
            modo=modo,
            fecha_historica=args.fecha_historica,
            escenario=args.escenario,
            hora_ref=args.hora_ref,
            lluvia_personalizada=args.lluvia,
            ventana_dedup_horas=args.ventana_dedup,
            usar_dedup=not args.sin_dedup,
            limpiar_estado=args.limpiar_estado,
        )
    except ErrorClimaAPI as exc:
        print(f"ERROR DE API CLIMÁTICA: {exc}", file=sys.stderr)
        print("Sugerencia: verifica conectividad o usa --demo / --fecha-historica para pruebas offline.", file=sys.stderr)
        return 1

    if args.como_json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
    else:
        imprimir_reporte(resultado)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
