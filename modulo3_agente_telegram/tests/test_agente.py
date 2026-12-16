"""Pruebas del Módulo 3 sin red: LLM y Telegram se reemplazan por funciones falsas."""

from __future__ import annotations

import copy
import json
import sys
import urllib.error
from pathlib import Path

import pandas as pd
import pytest

REPO_DIR = Path(__file__).resolve().parents[2]
MODULO3_DIR = Path(__file__).resolve().parents[1]
for ruta in (REPO_DIR / "modulo1_diagnostico" / "src", REPO_DIR / "modulo2_motor_alertas" / "src",
             REPO_DIR / "modulo2_motor_alertas", MODULO3_DIR, MODULO3_DIR / "src"):
    if str(ruta) not in sys.path:
        sys.path.insert(0, str(ruta))

import agente  # noqa: E402
import config  # noqa: E402
import deduplicacion  # noqa: E402
import etl  # noqa: E402
import llm  # noqa: E402
import memoria_y_resumen as mem  # noqa: E402
import prompts  # noqa: E402
import telegram_client as tg  # noqa: E402

REF = "2026-12-15 15:00"
ALERTA = {
    "zona": "Santiago",
    "nivel_sensibilidad": "Crítica",
    "tipo_alerta": "ACCION_INMEDIATA",
    "hora_objetivo": "2026-12-15 17:00",
    "aplicar_desde": "2026-12-15 16:00",
    "horizonte_horas": 2,
    "precipitacion_esperada_mm": 7.2,
    "riesgo": "ALTO",
    "ratio_proyectado": 1.7,
    "ratio_con_accion": 1.2,
    "pedidos_proyectados": 9.0,
    "pedidos_en_riesgo_proy": 3.0,
    "earnings_actual_mxn": 53,
    "earnings_recomendado_mxn": 62,
    "y_con_tope": False,
    "zonas_secundarias": ["Carretera Nacional", "Santa Catarina"],
    "es_escalamiento": False,
    "evidencia_historica": {"d_pedidos_pct": 26.0, "d_repartidores_pct": -45.0, "pct_saturadas_historico": 78.0},
}
PRE_ALERTA = dict(ALERTA, tipo_alerta="PRE_ALERTA_MONITOREO", hora_objetivo="2026-12-15 18:00",
                  aplicar_desde="2026-12-15 18:00", horizonte_horas=3)
CFG_ANTHROPIC = config.ConfigAgente("anthropic", "sk-ant-prueba", "claude-sonnet-5-5", "tok", "chat")


def respuesta_claude(frases: dict, t_in: int = 400, t_out: int = 120) -> dict:
    return {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(frases, ensure_ascii=False)}],
            "usage": {"input_tokens": t_in, "output_tokens": t_out}}


# --------------------------------------------------------------------------- guardrail


def test_guardrail_rechaza_los_dos_mensajes_falsos_de_la_revision():
    # Hallazgo C16 / H4: el guardrail anterior aprobaba ambos.
    falso = {"que_esperar": "Santiago riesgo ALTO: 55 mm/hr, ratio 9.9.",
             "por_que_actuar": "Subir de 66 a 54 MXN YA. Vigilar San Pedro."}
    ok, motivos = prompts.validar_frases(falso, ALERTA, REF)
    assert ok is False
    texto = " ".join(motivos)
    assert "9.9" in texto and "66" in texto and "San Pedro" in texto

    gasto_en_pre = {"que_esperar": "En lluvias parecidas, repartidores -45% y pedidos +26%.",
                    "por_que_actuar": "Subir YA para no perder pedidos."}
    ok, motivos = prompts.validar_frases(gasto_en_pre, PRE_ALERTA, REF)
    assert ok is False and any("pre-alerta" in m for m in motivos)


def test_guardrail_acepta_frases_con_cifras_de_los_datos():
    frases = {"que_esperar": "En lluvias parecidas se conectó 45% menos flota y 78% de las horas saturaron.",
              "por_que_actuar": "Sin acción, 3 de 9 pedidos superan la capacidad sana."}
    assert prompts.validar_frases(frases, ALERTA, REF) == (True, ())


def test_guardrail_rechaza_vaguedad_y_exceso_de_palabras():
    frases = {"que_esperar": "Conviene considerar subir incentivos. " + "palabra " * 30,
              "por_que_actuar": "Evaluar la situación."}
    ok, motivos = prompts.validar_frases(frases, ALERTA, REF)
    assert ok is False
    assert any("vaga" in m for m in motivos) and any("palabras" in m for m in motivos)


# --------------------------------------------------------------------------- mensaje


def test_mensaje_tiene_los_cinco_elementos_del_caso_y_cifras_del_motor():
    texto = prompts.renderizar_mensaje(ALERTA, prompts.frases_plantilla(ALERTA, REF), REF)
    assert texto.splitlines()[0] == "⚠️ SANTIAGO · Riesgo ALTO"                 # zona y nivel
    assert "📉 En lluvias parecidas" in texto                                  # qué se espera (histórico)
    assert "SUBIR earnings de 53 a 62 MXN desde las 16:00" in texto            # acción con número
    assert "programar antes de las 15:30" in texto                             # ventana para actuar
    assert "Vigilar: Carretera Nacional, Santa Catarina" in texto              # zonas secundarias
    palabras = [w for w in texto.split() if any(c.isalnum() for c in w)]
    assert len(palabras) <= 60                                                 # se lee en ~10 segundos


def test_pago_rige_desde_la_hora_de_riesgo_y_pre_alerta_no_gasta():
    # P5: sin efecto rezagado; si la lluvia ya está en la hora en curso se sube "ya".
    en_curso = dict(ALERTA, aplicar_desde="2026-12-15 15:00")
    assert "62 MXN ya, antes de las 15:30" in prompts.renderizar_mensaje(en_curso, prompts.frases_plantilla(en_curso, REF), REF)
    pre = prompts.renderizar_mensaje(PRE_ALERTA, prompts.frases_plantilla(PRE_ALERTA, REF), REF)
    assert "NO subir aún: mantener 53 MXN. Si a las 16:00 sigue el pronóstico, subir a 62 MXN" in pre


def test_simulacion_se_etiqueta_y_zona_con_guion_bajo_se_limpia():
    alerta = dict(ALERTA, zona="MTY_Apodaca_Huinalá")
    texto = prompts.renderizar_mensaje(alerta, prompts.frases_plantilla(alerta, REF), REF, simulacion=True)
    assert texto.startswith("[SIMULACIÓN]\n") and "APODACA HUINALÁ" in texto and "MTY_" not in texto


# --------------------------------------------------------------------------- LLM


def test_llm_valido_se_usa_y_se_cobra():
    frases = {"que_esperar": "En lluvias parecidas cayó 45% la flota.", "por_que_actuar": "Sin acción, 3 pedidos superan la capacidad sana."}
    capturado = {}

    def falso_post(url, headers, payload, timeout):
        capturado.update(payload)
        return respuesta_claude(frases)

    out, meta, motivos = llm.redactar_frases(ALERTA, REF, CFG_ANTHROPIC, http_post=falso_post)
    assert out == frases and motivos == () and meta.modo_redaccion == "llm"
    assert meta.costo_estimado_usd == pytest.approx(400 / 1e6 * 2 + 120 / 1e6 * 10)
    assert capturado["output_config"]["format"]["schema"] == prompts.ESQUEMA_FRASES
    assert "temperature" not in capturado and capturado["fallbacks"] == "default"


def test_llm_que_inventa_cifras_dos_veces_cae_a_plantilla():
    llamadas = []

    def falso_post(url, headers, payload, timeout):
        llamadas.append(payload["messages"][0]["content"])
        return respuesta_claude({"que_esperar": "Ratio 9.9 seguro.", "por_que_actuar": "Pagar 120 MXN."})

    out, meta, motivos = llm.redactar_frases(ALERTA, REF, CFG_ANTHROPIC, http_post=falso_post)
    assert len(llamadas) == 2 and "rechazada" in llamadas[1]          # reintento con los motivos
    assert out == prompts.frases_plantilla(ALERTA, REF)
    assert meta.proveedor == "plantilla" and meta.tokens_entrada == 800  # lo cobrado queda registrado
    assert any("9.9" in m for m in motivos)


def test_llm_caido_o_refusal_no_rompe_el_envio():
    def caido(url, headers, payload, timeout):
        raise OSError("sin red")

    out, meta, _ = llm.redactar_frases(ALERTA, REF, CFG_ANTHROPIC, http_post=caido)
    assert out == prompts.frases_plantilla(ALERTA, REF) and meta.modo_redaccion == "plantilla"
    with pytest.raises(llm.ErrorProveedorLLM, match="refusal"):
        llm.leer_respuesta({"stop_reason": "refusal", "content": []}, "anthropic")


def test_ollama_usa_api_chat_con_esquema():
    cfg = config.construir_configuracion({"LLM_PROVIDER": "ollama", "OLLAMA_HOST": "http://ollama:11434"})
    url, _, payload = llm.construir_peticion(prompts.construir_prompt_alerta(ALERTA, REF), cfg, prompts.ESQUEMA_FRASES)
    assert url == "http://ollama:11434/api/chat" and payload["format"] == prompts.ESQUEMA_FRASES
    assert payload["stream"] is False and cfg.llm_model == "qwen2.5:3b"
    texto, t_in, t_out = llm.leer_respuesta({"message": {"content": "<think>x</think>{}"}, "prompt_eval_count": 5, "eval_count": 7}, "ollama")
    assert (texto, t_in, t_out) == ("{}", 5, 7)


# --------------------------------------------------------------------------- configuración


def test_config_anthropic_por_defecto_y_env_gana_al_sistema(tmp_path):
    env = tmp_path / ".env"
    env.write_text("ANTHROPIC_API_KEY=sk-ant-del-env\nLLM_MODEL=claude-haiku-5-5\n", encoding="utf-8")
    cfg = config.cargar_configuracion(env, environ={"ANTHROPIC_API_KEY": "sk-ant-del-sistema"})
    assert cfg.llm_provider == "anthropic" and cfg.llm_api_key == "sk-ant-del-env" and cfg.llm_model == "claude-haiku-5-5"
    assert config.construir_configuracion({}).tiene_llm is False
    with pytest.raises(ValueError):
        config.construir_configuracion({"LLM_PROVIDER": "gemini"})


# --------------------------------------------------------------------------- flujo completo


def test_flujo_completo_antifatiga_memoria_y_reintento_si_telegram_falla(tmp_path):
    cfg = config.ConfigAgente("", "", "", "tok", "chat", ventana_memoria_horas=3.0, max_alertas_individuales=3)
    rutas = dict(ruta_mem=tmp_path / "memoria.json", ruta_log=tmp_path / "agente.jsonl")
    ok = lambda url, payload, timeout: {"ok": True, "result": {"message_id": 42}}  # noqa: E731

    def falla(url, payload, timeout):
        raise urllib.error.URLError("telegram caído")

    base = dict(fecha_historica="2024-03-08 11:00", dry_run=False, usar_llm=False, config=cfg, **rutas)

    caido = agente.ejecutar_agente(http_post_telegram=falla, **base)
    assert not rutas["ruta_mem"].exists()                     # nada confirmado: nada se recuerda

    r1 = agente.ejecutar_agente(http_post_telegram=ok, **base)
    tipos = [n["tipo_notificacion"] for n in r1["notificaciones"]]
    assert tipos == ["individual", "individual", "individual", "consolidada"]
    assert r1["notificaciones"][0]["mensaje"].startswith("[SIMULACIÓN]")
    assert r1["notificaciones"][0]["telegram"]["message_id"] == 42

    r2 = agente.ejecutar_agente(http_post_telegram=ok, **base)
    enviadas = sum(len(n["alerta_zonas"]) for n in r1["notificaciones"])
    assert r2["notificaciones"] == [] and len(r2["suprimidas_memoria"]) == enviadas
    assert all(not n["telegram"]["enviado"] for n in caido["notificaciones"])

    log = [json.loads(l) for l in rutas["ruta_log"].read_text(encoding="utf-8").splitlines()]
    assert len(log) == 3 and log[1]["notificaciones"][0]["llm"]["modo_redaccion"] == "plantilla"


def test_sin_riesgo_envia_confirmacion_solo_si_se_pide(tmp_path):
    cfg = config.ConfigAgente("", "", "", "tok", "chat")
    base = dict(escenario="madrugada_3am", dry_run=True, usar_llm=False, config=cfg,
                ruta_mem=tmp_path / "m.json", ruta_log=tmp_path / "l.jsonl")
    assert agente.ejecutar_agente(**base)["notificaciones"] == []
    r = agente.ejecutar_agente(confirmar_sin_riesgo=True, minutos_proxima_revision=15, **base)
    assert r["notificaciones"][0]["tipo_notificacion"] == "sin_riesgo"
    assert "sin riesgo de saturación" in r["notificaciones"][0]["mensaje"]


# --------------------------------------------------------------------------- otros


def test_resumen_real_vs_proyectado_del_8_de_marzo():
    texto = mem.generar_resumen_real_vs_proyectado("2024-03-08")
    assert "real vs proyectado" in texto and "anticipadas" in texto and "error medio" in texto


def test_dedup_del_modulo2_no_muta_entradas():
    alertas = [copy.deepcopy(ALERTA)]
    estado = {"Centro": {"emitida_en": "2026-12-15 14:30:00", "riesgo": "MEDIO", "tipo_alerta": "ACCION_INMEDIATA",
                         "earnings_recomendado_mxn": 75, "precipitacion_esperada_mm": 3.0}}
    copia_a, copia_e = copy.deepcopy(alertas), copy.deepcopy(estado)
    res = deduplicacion.evaluar_deduplicacion(alertas, estado, pd.Timestamp(REF))
    assert alertas == copia_a and estado == copia_e and "Santiago" in res.nuevo_estado


def test_telegram_dry_run_y_envio_simulado():
    assert tg.enviar_mensaje_telegram("hola", "", "", dry_run=True).modo_envio == "dry_run"
    res = tg.enviar_mensaje_telegram("alerta", "tok", "123", http_post=lambda u, p, t: {"ok": True, "result": {"message_id": 987}})
    assert res.enviado and res.message_id == 987


def test_etl_avisa_si_falta_la_fuente(tmp_path):
    with pytest.raises(etl.ErrorDatosETL, match="Falta el archivo fuente"):
        etl.leer_fuentes(origen=tmp_path)
