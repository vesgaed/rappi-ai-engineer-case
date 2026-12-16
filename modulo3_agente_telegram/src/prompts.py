"""Prompt, guardrail y plantillas del mensaje de Telegram.

Reparto de trabajo:
- El motor (Módulo 2) decide zona, riesgo, cifras y hora límite.
- El LLM solo redacta dos frases cortas: qué se espera que pase y por qué actuar.
- El código arma el mensaje y escribe todas las cifras de acción.
- El guardrail rechaza cualquier frase con un número que no esté en los datos de la alerta.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Mapping, Sequence

import pandas as pd

from modelos_agente import MensajePrompt

ZONAS_MONTERREY = (
    "Santiago", "Carretera Nacional", "Santa Catarina", "MTY_Apodaca_Huinalá", "Escobedo",
    "Independencia", "San Pedro", "Apodaca Centro", "La Fe", "San Nicolás", "MTY_Guadalupe",
    "Centro", "Cumbres Poniente", "Mitras Centro",
)
ICONO_RIESGO = {"CRÍTICO": "🚨", "ALTO": "⚠️", "MEDIO": "🟡", "BAJO": "ℹ️"}
UMBRAL_SATURACION = 1.8
MINUTOS_PARA_ACTUAR = 30

# Lo que pedimos al LLM y lo máximo que aceptamos (un poco de holgura).
PALABRAS_PEDIDAS = {"que_esperar": 20, "por_que_actuar": 16}
PALABRAS_MAXIMAS = {"que_esperar": 24, "por_que_actuar": 20}

FRASES_VAGAS = ("considerar", "considera ", "evaluar", "evalúa", "podría ajustarse", "si lo crees", "tal vez")
VERBOS_DE_GASTO = re.compile(r"\b(sub[ei]r?|suban?|sube|aument\w*|increment\w*|activ[ae]r?|pag[ae]r?)\b")

ESQUEMA_FRASES = {
    "type": "object",
    "properties": {
        "que_esperar": {"type": "string"},
        "por_que_actuar": {"type": "string"},
    },
    "required": ["que_esperar", "por_que_actuar"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "Eres el agente de operaciones de Rappi Monterrey. Escribes para un Operations Manager en campo "
    "que lee la alerta en Telegram en 10 segundos, a veces en medio de una operación activa.\n"
    "El mensaje ya muestra la zona, el riesgo, la lluvia, el ratio esperado, el pago, las horas y las zonas "
    "a vigilar. Tú solo escribes dos frases en español que agregan contexto, sin repetir eso:\n"
    f"- que_esperar (máximo {PALABRAS_PEDIDAS['que_esperar']} palabras): qué pasó en lluvias parecidas en esta "
    "zona según la evidencia histórica (repartidores, pedidos, horas saturadas).\n"
    f"- por_que_actuar (máximo {PALABRAS_PEDIDAS['por_que_actuar']} palabras): qué se pierde si no se actúa "
    "(pedidos por encima de la capacidad sana, clientes que esperan más).\n"
    "Reglas:\n"
    "1. Usa solo números que aparezcan en los DATOS. No calcules ni redondees cifras nuevas.\n"
    "2. No nombres otras zonas. No repitas montos en MXN, horas ni el ratio esperado.\n"
    "3. Directo y concreto. Nada de 'considerar' ni 'evaluar'.\n"
    "4. Si es PRE-ALERTA, no pidas gastar ahora: explica por qué conviene confirmar el pronóstico primero.\n"
    "Responde solo con el JSON pedido."
)


# --------------------------------------------------------------------------- utilidades


def nombre_visible(zona: str) -> str:
    """'MTY_Apodaca_Huinalá' -> 'Apodaca Huinalá'."""
    return str(zona).removeprefix("MTY_").replace("_", " ")


def _sin_acentos(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in base if unicodedata.category(c) != "Mn")


def _numeros(texto: str) -> set[str]:
    """Números del texto normalizados: '4.0' -> '4', '1,9' -> '1.9', '−37%' -> '37'."""
    salida = set()
    for crudo in re.findall(r"\d+(?:[.,]\d+)?", texto):
        valor = float(crudo.replace(",", "."))
        salida.add(f"{valor:g}")
    return salida


def es_pre_alerta(alerta: Mapping) -> bool:
    return alerta.get("tipo_alerta") == "PRE_ALERTA_MONITOREO"


def hora_limite(alerta: Mapping, timestamp_ref: str) -> str:
    """Hora (HH:MM) hasta la que hay que actuar.

    Acción inmediata: referencia + 30 min. Pre-alerta: referencia + 60 min, momento de confirmar.
    """
    minutos = 60 if es_pre_alerta(alerta) else MINUTOS_PARA_ACTUAR
    return (pd.Timestamp(timestamp_ref) + pd.Timedelta(minutes=minutos)).strftime("%H:%M")


def _hora_objetivo(alerta: Mapping) -> str:
    return pd.Timestamp(alerta["hora_objetivo"]).strftime("%H:%M")


def aplicar_desde(alerta: Mapping, timestamp_ref: str) -> str | None:
    """Hora desde la que rige el pago; None si la lluvia ya está en la hora en curso.

    Hallazgo P5: el pago solo mueve la flota en la misma hora, así que no conviene pagar antes.
    """
    inicio = alerta.get("aplicar_desde") or alerta["hora_objetivo"]
    inicio_ts = pd.Timestamp(inicio)
    if inicio_ts <= pd.Timestamp(timestamp_ref).floor("h"):
        return None
    return inicio_ts.strftime("%H:%M")


# --------------------------------------------------------------------------- prompt


def datos_de_la_alerta(alerta: Mapping, timestamp_ref: str) -> str:
    """Los únicos hechos que el LLM puede usar. El guardrail compara contra este texto."""
    ev = alerta.get("evidencia_historica") or {}
    tipo = "PRE-ALERTA (pronóstico a 3 h, aún sin gastar)" if es_pre_alerta(alerta) else "ACCIÓN INMEDIATA"
    lineas = [
        f"Zona: {nombre_visible(alerta['zona'])} (sensibilidad a la lluvia: {alerta.get('nivel_sensibilidad', 'Normal')})",
        f"Tipo: {tipo}. Riesgo: {alerta['riesgo']}",
        f"Lluvia esperada: {alerta['precipitacion_esperada_mm']:.1f} mm/h a las {_hora_objetivo(alerta)}",
        f"Ratio esperado: {alerta['ratio_proyectado']:.1f} pedidos por repartidor "
        f"(sano 0.9 a 1.2; saturación sobre {UMBRAL_SATURACION})",
        f"Evidencia histórica en lluvias parecidas en esta zona: repartidores conectados "
        f"{ev.get('d_repartidores_pct', 0):+.0f}%, pedidos {ev.get('d_pedidos_pct', 0):+.0f}%, "
        f"{ev.get('pct_saturadas_historico', 0):.0f}% de esas horas terminaron saturadas",
        f"Pedidos esperados en la hora: {alerta.get('pedidos_proyectados', 0):.0f}; "
        f"de ellos, por encima de la capacidad sana (1.2 por repartidor) si no se actúa: "
        f"{alerta.get('pedidos_en_riesgo_proy', 0):.0f}",
        f"Hora límite para decidir: {hora_limite(alerta, timestamp_ref)}",
    ]
    desde = aplicar_desde(alerta, timestamp_ref)
    if desde and not es_pre_alerta(alerta):
        lineas.append(f"El pago rige desde las {desde}: antes no mueve la flota (en el histórico no hay efecto rezagado)")
    if alerta.get("y_con_tope"):
        lineas.append(
            f"Aun con el pago máximo histórico el ratio queda en {alerta['ratio_con_accion']:.1f}"
        )
    return "\n".join(lineas)


def construir_prompt_alerta(alerta: Mapping, timestamp_ref: str, motivos_previos: Sequence[str] = ()) -> MensajePrompt:
    usuario = "DATOS:\n" + datos_de_la_alerta(alerta, timestamp_ref)
    if motivos_previos:
        usuario += "\n\nTu respuesta anterior fue rechazada por: " + "; ".join(motivos_previos) + ". Corrígela."
    return MensajePrompt(system_prompt=SYSTEM_PROMPT, user_prompt=usuario)


# --------------------------------------------------------------------------- guardrail


def validar_frases(frases: Mapping[str, str], alerta: Mapping, timestamp_ref: str) -> tuple[bool, tuple[str, ...]]:
    """Revisa las dos frases del LLM antes de publicarlas. Devuelve (válidas, motivos)."""
    motivos: list[str] = []
    permitidos = _numeros(datos_de_la_alerta(alerta, timestamp_ref))
    zonas_permitidas = {_sin_acentos(nombre_visible(alerta["zona"]))}

    for campo in ("que_esperar", "por_que_actuar"):
        texto = str(frases.get(campo, "")).strip()
        if not texto:
            motivos.append(f"{campo}: vacío")
            continue
        normal = _sin_acentos(texto)

        inventados = sorted(_numeros(texto) - permitidos)
        if inventados:
            motivos.append(f"{campo}: números que no están en los datos ({', '.join(inventados)})")

        otras = [z for z in ZONAS_MONTERREY if _sin_acentos(nombre_visible(z)) in normal
                 and _sin_acentos(nombre_visible(z)) not in zonas_permitidas]
        if otras:
            motivos.append(f"{campo}: nombra otra zona ({', '.join(nombre_visible(z) for z in otras)})")

        vagas = [f for f in FRASES_VAGAS if f in normal]
        if vagas:
            motivos.append(f"{campo}: frase vaga ({vagas[0].strip()})")

        if es_pre_alerta(alerta) and VERBOS_DE_GASTO.search(normal):
            motivos.append(f"{campo}: pide gastar en una pre-alerta")

        if len(texto.split()) > PALABRAS_MAXIMAS[campo]:
            motivos.append(f"{campo}: más de {PALABRAS_MAXIMAS[campo]} palabras")

    return (not motivos), tuple(motivos)


# --------------------------------------------------------------------------- plantillas y mensaje


def frases_plantilla(alerta: Mapping, timestamp_ref: str) -> dict[str, str]:
    """Frases de respaldo cuando no hay LLM o su respuesta no pasa el guardrail."""
    ev = alerta.get("evidencia_historica") or {}
    que_esperar = (
        f"En lluvias parecidas aquí: repartidores {ev.get('d_repartidores_pct', 0):+.0f}%, "
        f"pedidos {ev.get('d_pedidos_pct', 0):+.0f}%; {ev.get('pct_saturadas_historico', 0):.0f}% "
        "de esas horas terminaron saturadas."
    )
    if es_pre_alerta(alerta):
        por_que = "El pronóstico a 3 h falla más; confirmar antes de gastar evita pagar de más."
    else:
        por_que = f"Sin acción, ~{alerta.get('pedidos_en_riesgo_proy', 0):.0f} pedidos por hora superan la capacidad sana."
    return {"que_esperar": que_esperar, "por_que_actuar": por_que}


def renderizar_mensaje(
    alerta: Mapping,
    frases: Mapping[str, str],
    timestamp_ref: str,
    simulacion: bool = False,
) -> str:
    """Arma el mensaje final. Todas las cifras salen de la alerta, nunca del LLM."""
    zona = nombre_visible(alerta["zona"]).upper()
    riesgo = str(alerta["riesgo"]).upper()
    limite = hora_limite(alerta, timestamp_ref)
    x, y = alerta["earnings_actual_mxn"], alerta["earnings_recomendado_mxn"]
    escalamiento = " · ESCALAMIENTO" if alerta.get("es_escalamiento") else ""

    if es_pre_alerta(alerta):
        encabezado = f"⏳ {zona} · Pre-alerta riesgo {riesgo}{escalamiento}"
        accion = f"⏸️ NO subir aún: mantener {x} MXN. Si a las {limite} sigue el pronóstico, subir a {y} MXN"
    else:
        encabezado = f"{ICONO_RIESGO.get(riesgo, '⚠️')} {zona} · Riesgo {riesgo}{escalamiento}"
        tope = f" (tope histórico, deja ~{alerta['ratio_con_accion']:.1f})" if alerta.get("y_con_tope") else ""
        desde = aplicar_desde(alerta, timestamp_ref)
        if desde:
            accion = f"✅ SUBIR earnings de {x} a {y} MXN{tope} desde las {desde} · programar antes de las {limite}"
        else:
            accion = f"✅ SUBIR earnings de {x} a {y} MXN{tope} ya, antes de las {limite}"

    secundarias = ", ".join(nombre_visible(z) for z in alerta.get("zonas_secundarias") or ()) or "ninguna"
    lineas = [
        encabezado,
        f"🌧️ {alerta['precipitacion_esperada_mm']:.1f} mm/h a las {_hora_objetivo(alerta)} · "
        f"~{alerta['ratio_proyectado']:.1f} pedidos por repartidor (saturación > {UMBRAL_SATURACION})",
        f"📉 {frases['que_esperar']}",
        accion,
        f"💡 {frases['por_que_actuar']}",
        f"👀 Vigilar: {secundarias}",
    ]
    if simulacion:
        lineas.insert(0, "[SIMULACIÓN]")
    return "\n".join(lineas)


def renderizar_consolidado(alertas: Sequence[Mapping], timestamp_ref: str, simulacion: bool = False) -> str:
    """Un solo mensaje para las zonas que no van en mensaje propio (evita la fatiga de alertas)."""
    limite = (pd.Timestamp(timestamp_ref) + pd.Timedelta(minutes=MINUTOS_PARA_ACTUAR)).strftime("%H:%M")
    lineas = [f"🌧️ Otras {len(alertas)} zonas en riesgo · actuar antes de las {limite}"]
    for a in alertas:
        hora = _hora_objetivo(a)
        if es_pre_alerta(a):
            accion = f"pre-alerta: mantener {a['earnings_actual_mxn']}, preparar {a['earnings_recomendado_mxn']} MXN"
        else:
            desde = aplicar_desde(a, timestamp_ref)
            accion = (f"subir de {a['earnings_actual_mxn']} a {a['earnings_recomendado_mxn']} MXN "
                      + (f"desde las {desde}" if desde else "ya"))
        lineas.append(f"• {nombre_visible(a['zona'])} · {a['riesgo']} ~{a['ratio_proyectado']:.1f} a las {hora} → {accion}")
    if simulacion:
        lineas.insert(0, "[SIMULACIÓN]")
    return "\n".join(lineas)


def renderizar_sin_riesgo(resumen_ciudad: Mapping, timestamp_ref: str, minutos_proxima: int, simulacion: bool = False) -> str:
    """Confirmación corta cuando no hay alertas (prueba de que el sistema está vivo)."""
    ref = pd.Timestamp(timestamp_ref)
    proxima = (ref + pd.Timedelta(minutes=minutos_proxima)).strftime("%H:%M")
    zona = resumen_ciudad.get("zona_lluvia_max") or ""
    donde = f" ({nombre_visible(zona)})" if zona and resumen_ciudad.get("lluvia_max_3h_mm", 0) > 0 else ""
    lineas = [
        "✅ Monterrey sin riesgo de saturación por lluvia",
        f"🌦️ Lluvia máxima próximas 3 h: {resumen_ciudad.get('lluvia_max_3h_mm', 0):.1f} mm/h{donde} · "
        f"revisado {ref.strftime('%H:%M')}",
        f"🔁 Próxima revisión: {proxima}",
    ]
    if simulacion:
        lineas.insert(0, "[SIMULACIÓN]")
    return "\n".join(lineas)
