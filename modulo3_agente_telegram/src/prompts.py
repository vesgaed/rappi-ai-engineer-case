"""Funciones puras de diseño de prompts, guardrails numéricos y plantillas deterministas."""

from __future__ import annotations

import re
from typing import Mapping, Sequence

from modelos_agente import MensajePrompt

ICONO_RIESGO = {
    "CRÍTICO": "🚨",
    "ALTO": "⚠️",
    "MEDIO": "🟡",
    "BAJO": "ℹ️",
}

FRASES_VAGAS_PROHIBIDAS = (
    "considerar subir",
    "evaluar subir",
    "evaluar incremento",
    "podría ajustarse",
    "ajustar incentivos si",
)

SYSTEM_PROMPT_ALERTA = (
    "Eres el Agente de Operaciones en tiempo real de Rappi Monterrey. "
    "Redactas alertas de Telegram para un Operations Manager en campo que debe leerlas en 10 segundos "
    "y saber exactamente qué hacer.\n"
    "REGLAS ESTRICTAS:\n"
    "1. Usa exactamente 5 líneas cortas, en español directo y escaneable.\n"
    "2. Incluye obligatoriamente: (a) Zona y nivel de riesgo, (b) qué se espera según el histórico, "
    "(c) acción concreta con los números EXACTOS en MXN (ej. 'Subir earnings de X a Y MXN'), "
    "(d) ventana de tiempo para actuar, y (e) zonas secundarias a monitorear.\n"
    "3. PROHIBIDO alterar, redondear o inventar cifras (mm/hr, ratio proyectado, X o Y MXN). "
    "PROHIBIDO lenguaje vago ('considerar subir', 'evaluar incremento'). "
    "Escribe los nombres de zona exactamente como se reciben (ej. MTY_Guadalupe, MTY_Apodaca_Huinalá).\n"
    "4. Máximo 95 palabras. Sin encabezados largos ni despedidas."
)


def construir_prompt_alerta(alerta: Mapping) -> MensajePrompt:
    """Función pura: genera el prompt contextualizado para una alerta individual."""
    ev = alerta.get("evidencia_historica") or {}
    secundarias = ", ".join(alerta.get("zonas_secundarias") or ()) or "Ninguna"
    es_pre = alerta.get("tipo_alerta") == "PRE_ALERTA_MONITOREO"
    icono = "⏳" if es_pre else ICONO_RIESGO.get(str(alerta["riesgo"]).upper(), "⚠️")

    instruccion_accion = (
        f"Pre-alerta (3h): mantener {alerta['earnings_actual_mxn']} MXN ahora y preparar subida a "
        f"{alerta['earnings_recomendado_mxn']} MXN para {alerta['hora_objetivo'][-5:]} h si persiste"
        if es_pre
        else f"Subir earnings de {alerta['earnings_actual_mxn']} a {alerta['earnings_recomendado_mxn']} MXN"
    )

    user_prompt = (
        f"Redacta la alerta de Telegram con estos datos verificados:\n"
        f"- Icono sugerido: {icono}\n"
        f"- Zona: {alerta['zona']} (sensibilidad {alerta.get('nivel_sensibilidad', 'Normal')})\n"
        f"- Nivel de riesgo: {alerta['riesgo']}\n"
        f"- Pronóstico: {alerta['precipitacion_esperada_mm']:.1f} mm/hr {alerta['ventana_texto']} "
        f"(hora crítica {alerta.get('hora_objetivo', '')[-5:]} h)\n"
        f"- Impacto esperado según histórico: ratio proyectado ~{alerta['ratio_proyectado']:.1f} "
        f"(base seca {alerta.get('ratio_base', 1.0):.2f}; en lluvia similar pedidos {ev.get('d_pedidos_pct', 0):+.0f}%, "
        f"repartidores {ev.get('d_repartidores_pct', 0):+.0f}%, ~{alerta.get('pedidos_en_riesgo_proy', 0):.0f} pedidos en riesgo)\n"
        f"- Acción concreta: {instruccion_accion}\n"
        f"- Ventana para actuar: {alerta['ventana_accion']}\n"
        f"- Zonas secundarias: {secundarias}"
    )
    return MensajePrompt(system_prompt=SYSTEM_PROMPT_ALERTA, user_prompt=user_prompt)


def _formatear_item_consolidado(alerta: Mapping) -> str:
    """Función pura: formatea una zona dentro del mensaje consolidado según su horizonte."""
    if alerta.get("tipo_alerta") == "PRE_ALERTA_MONITOREO":
        hora_obj = str(alerta.get("hora_objetivo", ""))[-5:]
        detalle_accion = (
            f"pre-alerta: mantener {alerta['earnings_actual_mxn']} MXN y "
            f"preparar {alerta['earnings_recomendado_mxn']} MXN para {hora_obj} h"
        )
    else:
        detalle_accion = (
            f"subir de {alerta['earnings_actual_mxn']} a "
            f"{alerta['earnings_recomendado_mxn']} MXN ({alerta['ventana_accion']})"
        )
    return (
        f"• {alerta['zona']} ({alerta['riesgo']}, ~{alerta['ratio_proyectado']:.1f}, "
        f"{alerta['precipitacion_esperada_mm']:.1f} mm/hr): {detalle_accion}"
    )


def construir_prompt_tormenta_consolidada(
    alertas_restantes: Sequence[Mapping],
    timestamp_ref: str,
) -> MensajePrompt:
    """Función pura: prompt para agrupar zonas secundarias y evitar alert fatigue."""
    lineas = [_formatear_item_consolidado(a) for a in alertas_restantes]
    user_prompt = (
        f"Consolida estas {len(alertas_restantes)} zonas adicionales con alerta activa ({timestamp_ref}) "
        "en UN solo mensaje compacto de Telegram (máx. 120 palabras), conservando exactamente "
        "cada zona, su riesgo y sus montos 'de X a Y MXN' o pre-alerta:\n" + "\n".join(lineas)
    )
    return MensajePrompt(
        system_prompt=(
            "Eres el Agente de Operaciones de Rappi Monterrey. Resume múltiples alertas zonales "
            "en un único mensaje escaneable en 10 segundos sin alterar ningún número ni omitir zonas."
        ),
        user_prompt=user_prompt,
    )


def validar_mensaje_alerta(texto: str, alerta: Mapping) -> tuple[bool, tuple[str, ...]]:
    """Guardrail funcional puro: audita fidelidad numérica, accionabilidad y brevedad."""
    motivos: list[str] = []
    limpio = texto.strip()
    lower = limpio.lower()

    if not limpio:
        return False, ("mensaje vacío",)

    zona = str(alerta["zona"]).lower()
    if zona not in lower and zona.replace("_", " ") not in lower:
        motivos.append(f"falta zona '{alerta['zona']}'")

    riesgo = str(alerta["riesgo"]).lower()
    if riesgo not in lower:
        motivos.append(f"falta nivel de riesgo '{alerta['riesgo']}'")

    x_str = str(alerta["earnings_actual_mxn"])
    y_str = str(alerta["earnings_recomendado_mxn"])
    if not re.search(rf"\b{re.escape(x_str)}\b", limpio) or not re.search(rf"\b{re.escape(y_str)}\b", limpio):
        motivos.append(f"faltan montos exactos {x_str} y {y_str}")

    if "mxn" not in lower:
        motivos.append("falta unidad MXN")

    secundarias = [str(z) for z in (alerta.get("zonas_secundarias") or ()) if str(z).strip()]
    if secundarias and not any(
        (z.lower() in lower or z.lower().replace("_", " ") in lower) for z in secundarias
    ):
        motivos.append("falta al menos una zona secundaria")

    for vaga in FRASES_VAGAS_PROHIBIDAS:
        if vaga in lower:
            motivos.append(f"contiene frase vaga '{vaga}'")

    palabras = len(limpio.split())
    if palabras > 130:
        motivos.append(f"excede 130 palabras ({palabras})")

    return len(motivos) == 0, tuple(motivos)


def renderizar_mensaje_determinista(alerta: Mapping) -> str:
    """Plantilla determinista de 10 segundos (respaldo seguro ante fallo o alucinación del LLM)."""
    ev = alerta.get("evidencia_historica") or {}
    secundarias = ", ".join(alerta.get("zonas_secundarias") or ()) or "Ninguna"
    es_pre = alerta.get("tipo_alerta") == "PRE_ALERTA_MONITOREO"
    riesgo = str(alerta["riesgo"]).upper()
    icono = "⏳" if es_pre else ICONO_RIESGO.get(riesgo, "⚠️")
    escalamiento = " [ESCALAMIENTO]" if alerta.get("es_escalamiento") else ""

    if es_pre:
        linea_accion = (
            f"• Acción: Pre-alerta — mantener {alerta['earnings_actual_mxn']} MXN ahora y "
            f"preparar subida a {alerta['earnings_recomendado_mxn']} MXN"
        )
    else:
        linea_accion = (
            f"• Acción: Subir earnings de {alerta['earnings_actual_mxn']} a "
            f"{alerta['earnings_recomendado_mxn']} MXN"
        )

    return "\n".join([
        f"{icono} {alerta['zona']} — Riesgo {riesgo}{escalamiento} (sensibilidad {alerta.get('nivel_sensibilidad', 'Normal')})",
        (
            f"• Esperado: {alerta['precipitacion_esperada_mm']:.1f} mm/hr {alerta['ventana_texto']} → "
            f"ratio ~{alerta['ratio_proyectado']:.1f} (histórico: {ev.get('d_repartidores_pct', 0):+.0f}% flota, "
            f"~{alerta.get('pedidos_en_riesgo_proy', 0):.0f} pedidos en riesgo)"
        ),
        linea_accion,
        f"• Ventana: {alerta['ventana_accion']}",
        f"• Monitorear también: {secundarias}",
    ])


def renderizar_consolidado_determinista(
    alertas_restantes: Sequence[Mapping],
    timestamp_ref: str,
) -> str:
    """Plantilla determinista consolidada para evitar alert fatigue en tormentas amplias."""
    encabezado = (
        f"🌧️ Consolidado Monterrey ({timestamp_ref}) — {len(alertas_restantes)} zonas adicionales en seguimiento:"
    )
    items = [_formatear_item_consolidado(a) for a in alertas_restantes]
    return "\n".join([encabezado, *items])
