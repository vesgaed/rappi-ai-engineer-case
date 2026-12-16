"""Tests unitarios, de pureza funcional y de integración offline para el Módulo 3 (y refuerzos M1/M2)."""

from __future__ import annotations

import copy
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd
import pytest

REPO_DIR = Path(__file__).resolve().parents[2]
MODULO1_SRC = REPO_DIR / "modulo1_diagnostico" / "src"
MODULO2_SRC = REPO_DIR / "modulo2_motor_alertas" / "src"
MODULO3_DIR = Path(__file__).resolve().parents[1]

for ruta in (str(REPO_DIR), str(MODULO1_SRC), str(MODULO2_SRC), str(MODULO3_DIR), str(MODULO3_DIR / "src")):
    if ruta not in sys.path:
        sys.path.insert(0, ruta)

import agente  # noqa: E402
import config  # noqa: E402
import deduplicacion  # noqa: E402
import etl  # noqa: E402
import interfaz_web as web  # noqa: E402
import llm  # noqa: E402
import memoria_y_resumen as mem  # noqa: E402
import prompts  # noqa: E402
import simulador_operacion as sim  # noqa: E402
import telegram_client as tg  # noqa: E402


ALERTA_EJEMPLO = {
    "zona": "Santiago",
    "nivel_sensibilidad": "Crítica",
    "tipo_alerta": "ACCION_INMEDIATA",
    "hora_objetivo": "2026-12-15 17:00",
    "horizonte_horas": 2,
    "ventana_texto": "en las próximas 2 horas",
    "precipitacion_esperada_mm": 7.2,
    "rain_bin": "5-8",
    "riesgo": "ALTO",
    "ratio_base": 0.62,
    "ratio_proyectado": 2.2,
    "pedidos_proyectados": 4.5,
    "pedidos_en_riesgo_proy": 2.1,
    "deficit_rt_proy": 1.8,
    "earnings_actual_mxn": 54,
    "earnings_recomendado_mxn": 66,
    "prima_mxn": 12.0,
    "accion_recomendada": "subir earnings de 54 a 66 MXN en los próximos 30 min",
    "ventana_accion": "en los próximos 30 min",
    "zonas_secundarias": ["Carretera Nacional", "Santa Catarina"],
    "es_escalamiento": False,
    "evidencia_historica": {
        "d_ratio_historico": 1.61,
        "d_pedidos_pct": 23.7,
        "d_repartidores_pct": -60.0,
        "pct_saturadas_historico": 78.3,
    },
}


def test_etl_lanza_error_especifico_si_falta_fuente(tmp_path):
    with pytest.raises(etl.ErrorDatosETL, match="Falta el archivo fuente"):
        etl.leer_fuentes(origen=tmp_path)


def test_pureza_evaluar_deduplicacion_no_muta_entradas():
    alertas = [copy.deepcopy(ALERTA_EJEMPLO)]
    estado = {
        "Centro": {
            "emitida_en": "2026-12-15 14:30:00",
            "riesgo": "MEDIO",
            "tipo_alerta": "ACCION_INMEDIATA",
            "earnings_recomendado_mxn": 75,
            "precipitacion_esperada_mm": 3.0,
        }
    }
    copia_alertas = copy.deepcopy(alertas)
    copia_estado = copy.deepcopy(estado)

    res = deduplicacion.evaluar_deduplicacion(alertas, estado, pd.Timestamp("2026-12-15 15:00"))
    assert alertas == copia_alertas
    assert estado == copia_estado
    assert len(res.emitidas) == 1
    assert "Santiago" in res.nuevo_estado


def test_config_autodetecta_proveedores():
    cfg_gem = config.construir_configuracion({"LLM_API_KEY": "AIzaTestKey123"})
    assert cfg_gem.llm_provider == "gemini"
    assert cfg_gem.llm_model == "gemini-2.0-flash"

    cfg_oa = config.construir_configuracion({"OPENAI_API_KEY": "sk-test", "TELEGRAM_BOT_TOKEN": "123:abc"})
    assert cfg_oa.llm_provider == "openai"
    assert cfg_oa.tiene_llm is True
    assert cfg_oa.tiene_telegram is False


def test_guardrail_valida_mensaje_exacto_y_rechaza_alucinacion():
    bueno = prompts.renderizar_mensaje_determinista(ALERTA_EJEMPLO)
    ok, motivos = prompts.validar_mensaje_alerta(bueno, ALERTA_EJEMPLO)
    assert ok is True and motivos == ()

    alucinado = "⚠️ Santiago — Riesgo ALTO. Considerar subir earnings de 54 a 99 MXN. Vigilar Carretera Nacional."
    ok_mal, motivos_mal = prompts.validar_mensaje_alerta(alucinado, ALERTA_EJEMPLO)
    assert ok_mal is False
    assert any("66" in m for m in motivos_mal)
    assert any("frase vaga" in m for m in motivos_mal)


def test_llm_openai_gemini_y_costo_usd():
    cfg_oa = config.ConfigAgente("openai", "sk-test", "gpt-4o-mini", "", "")

    def mock_oa(url, headers, payload, timeout):
        return {
            "choices": [{"message": {"content": prompts.renderizar_mensaje_determinista(ALERTA_EJEMPLO)}}],
            "usage": {"prompt_tokens": 400, "completion_tokens": 100},
        }

    texto, resp, valido, _ = llm.redactar_alerta_con_respaldo(ALERTA_EJEMPLO, cfg_oa, http_post=mock_oa)
    assert valido is True
    assert resp.modo_redaccion == "llm"
    assert resp.costo_estimado_usd == pytest.approx(0.00012, abs=1e-6)
    assert "Santiago" in texto

    cfg_gem = config.ConfigAgente("gemini", "AIza-test", "gemini-2.0-flash", "", "")

    def mock_gem(url, headers, payload, timeout):
        return {
            "candidates": [{"content": {"parts": [{"text": prompts.renderizar_mensaje_determinista(ALERTA_EJEMPLO)}]}}],
            "usageMetadata": {"promptTokenCount": 400, "candidatesTokenCount": 100},
        }

    _, resp_g, valido_g, _ = llm.redactar_alerta_con_respaldo(ALERTA_EJEMPLO, cfg_gem, http_post=mock_gem)
    assert valido_g is True and resp_g.proveedor == "gemini"


def test_llm_cae_a_fallback_determinista_si_falla_red(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda *_: None)
    cfg = config.ConfigAgente("openai", "sk-test", "gpt-4o-mini", "", "")

    def broken_post(url, headers, payload, timeout):
        raise urllib.error.URLError("red caída")

    texto, resp, valido, _ = llm.redactar_alerta_con_respaldo(ALERTA_EJEMPLO, cfg, http_post=broken_post)
    assert valido is True
    assert resp.modo_redaccion == "fallback_determinista"
    assert resp.costo_estimado_usd == 0.0
    assert "54 a 66 MXN" in texto


def test_telegram_client_envio_real_mock_y_dry_run():
    res_dry = tg.enviar_mensaje_telegram("hola", "", "", dry_run=True)
    assert res_dry.modo_envio == "dry_run" and res_dry.enviado is False

    def mock_tg(url, payload, timeout):
        assert "/sendMessage" in url
        return {"ok": True, "result": {"message_id": 987}}

    res_ok = tg.enviar_mensaje_telegram("alerta", "tok", "12345", dry_run=False, http_post=mock_tg)
    assert res_ok.enviado is True and res_ok.message_id == 987


def test_antifatiga_y_memoria_end_to_end(tmp_path):
    cfg = config.ConfigAgente("", "", "", "tok", "chat123", ventana_memoria_horas=3.0, max_alertas_individuales=3)
    ruta_mem = tmp_path / "memoria.json"
    ruta_log = tmp_path / "agente.jsonl"

    def mock_tg(url, payload, timeout):
        return {"ok": True, "result": {"message_id": 42}}

    # Backtesting 8 de marzo (14 zonas): anti-fatiga consolida en 3 individuales + 1 consolidado = 4 mensajes
    res1 = agente.ejecutar_agente(
        fecha_historica="2024-03-08 11:00",
        dry_run=False,
        usar_llm=False,
        usar_memoria=True,
        config=cfg,
        ruta_memoria=ruta_mem,
        ruta_log=ruta_log,
        http_post_telegram=mock_tg,
    )
    assert len(res1["notificaciones"]) == 4
    assert [n["tipo_notificacion"] for n in res1["notificaciones"]] == [
        "individual", "individual", "individual", "consolidada"
    ]

    # Segunda corrida inmediata: todas suprimidas por memoria
    res2 = agente.ejecutar_agente(
        fecha_historica="2024-03-08 11:00",
        dry_run=False,
        usar_llm=False,
        usar_memoria=True,
        config=cfg,
        ruta_memoria=ruta_mem,
        ruta_log=ruta_log,
        http_post_telegram=mock_tg,
    )
    assert res2["notificaciones"] == []
    assert len(res2["suprimidas_memoria"]) == 14


def test_resumen_diario_historico_bonus():
    resumen = mem.generar_resumen_diario_historico("2024-03-08")
    assert "2024-03-08" in resumen
    assert "8.4 mm/hr" in resumen
    assert "Carretera Nacional" in resumen


def test_consolidado_pre_alerta_limpio_y_validacion_zona_guion_bajo():
    alerta_pre = dict(
        ALERTA_EJEMPLO,
        zona="San Pedro",
        tipo_alerta="PRE_ALERTA_MONITOREO",
        hora_objetivo="2026-12-15 18:00",
        ventana_texto="en 3 horas",
        ventana_accion="confirmar en 60 min (para las 18:00 h)",
    )
    cons = prompts.renderizar_consolidado_determinista([alerta_pre], "2026-12-15 15:00")
    assert "pre-alerta: mantener 54 MXN" in cons
    assert "((" not in cons and "))" not in cons

    alerta_guad = dict(ALERTA_EJEMPLO, zona="MTY_Guadalupe", zonas_secundarias=["MTY_Apodaca_Huinalá"])
    msg_espacios = "⚠️ MTY Guadalupe — Riesgo ALTO. Subir earnings de 54 a 66 MXN ahora. Vigilar MTY Apodaca Huinalá."
    ok, motivos = prompts.validar_mensaje_alerta(msg_espacios, alerta_guad)
    assert ok is True, motivos


def test_simulador_operacion_ciclo_5_etapas_y_estado(tmp_path):
    cfg = config.ConfigAgente("", "", "", "tok", "chat123", ventana_memoria_horas=3.0, max_alertas_individuales=3)
    ruta_mem = tmp_path / "mem_ciclo.json"
    ruta_log = tmp_path / "log_ciclo.jsonl"

    def mock_tg(url, payload, timeout):
        return {"ok": True, "result": {"message_id": 101}}

    ciclo = sim.simular_ciclo_operacional(
        fecha_base="2026-12-15",
        dry_run=False,
        usar_llm=False,
        ruta_memoria=ruta_mem,
        ruta_log=ruta_log,
        config=cfg,
        http_post_telegram=mock_tg,
    )
    etapas = ciclo["etapas"]
    assert len(etapas) == 5
    assert etapas[0]["notificaciones_enviadas"] == 2
    assert etapas[1]["tipos"] == ["individual", "individual", "individual", "consolidada"]
    assert etapas[2]["notificaciones_enviadas"] == 0 and len(etapas[2]["suprimidas_memoria"]) == 5
    assert etapas[3]["notificaciones_enviadas"] == 1 and len(etapas[3]["suprimidas_memoria"]) == 4
    assert etapas[4]["tipos"] == ["resumen_diario"]

    estado = sim.obtener_estado_operacion(
        ruta_env=tmp_path / "no_existe.env",
        ruta_estado_motor=tmp_path / "no_motor.json",
        ruta_memoria_agente=ruta_mem,
        ruta_log_motor=tmp_path / "no_motor.jsonl",
        ruta_log_agente=ruta_log,
    )
    assert len(estado["memoria"]["agente_zonas_activas"]) == 5
    assert estado["auditoria"]["corridas_agente"] == 4

    limp = sim.limpiar_operacion(
        incluye_logs=True,
        ruta_estado_motor=tmp_path / "no_motor.json",
        ruta_memoria_agente=ruta_mem,
        ruta_log_motor=tmp_path / "no_motor.jsonl",
        ruta_log_agente=ruta_log,
    )
    assert str(ruta_mem) in limp["archivos_eliminados"]
    assert str(ruta_log) in limp["archivos_eliminados"]


def test_llm_local_ollama_sin_api_key_y_limpieza_think():
    cfg = config.construir_configuracion({"LLM_PROVIDER": "ollama", "LLM_MODEL": "qwen2.5:3b"})
    assert cfg.es_llm_local is True
    assert cfg.tiene_llm is True
    assert cfg.llm_base_url == "http://127.0.0.1:11434/v1/chat/completions"

    def mock_ollama_post(url, headers, payload, timeout):
        assert url == "http://127.0.0.1:11434/v1/chat/completions"
        assert timeout >= 40.0
        msg = prompts.renderizar_mensaje_determinista(ALERTA_EJEMPLO)
        return {
            "choices": [{"message": {"content": f"<think>razonamiento interno</think>\n{msg}"}}],
            "usage": {"prompt_tokens": 350, "completion_tokens": 90},
        }

    texto, resp, valido, _ = llm.redactar_alerta_con_respaldo(ALERTA_EJEMPLO, cfg, http_post=mock_ollama_post)
    assert valido is True
    assert resp.modo_redaccion == "llm"
    assert resp.costo_estimado_usd == 0.0
    assert "<think>" not in texto

    verif = llm.verificar_conexion_llm(
        cfg,
        http_get=lambda url, timeout: {"models": [{"name": "qwen2.5:3b"}]},
    )
    assert verif["ok"] is True
    assert verif["proveedor"] == "ollama"


def test_interfaz_web_endpoints_y_mapa_svg():
    servidor = web.crear_servidor("127.0.0.1", 0)
    puerto = servidor.server_address[1]
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        base = f"http://127.0.0.1:{puerto}"
        with urllib.request.urlopen(f"{base}/", timeout=5) as r_html:
            html_txt = r_html.read().decode("utf-8")
            assert "Rappi Ops Center" in html_txt

        with urllib.request.urlopen(f"{base}/api/init", timeout=5) as r_init:
            d_init = json.loads(r_init.read().decode("utf-8"))
            assert d_init["ok"] is True
            assert len(d_init["zonas_svg"]) == 14

        req_ej = urllib.request.Request(
            f"{base}/api/ejecutar",
            data=json.dumps({
                "fuente": "escenario",
                "escenario": "frente_sur",
                "usar_llm": False,
                "usar_memoria": False,
                "enviar_telegram": False,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_ej, timeout=10) as r_ej:
            d_ej = json.loads(r_ej.read().decode("utf-8"))
            assert d_ej["ok"] is True
            assert len(d_ej["motor"]["alertas_emitidas"]) >= 1
            assert len(d_ej["agente"]["notificaciones"]) >= 1

        req_ci = urllib.request.Request(
            f"{base}/api/ciclo",
            data=json.dumps({"usar_llm": False, "enviar_telegram": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req_ci, timeout=10) as r_ci:
            d_ci = json.loads(r_ci.read().decode("utf-8"))
            assert d_ci["ok"] is True
            assert len(d_ci["ciclo"]["etapas"]) == 5
    finally:
        servidor.shutdown()
        servidor.server_close()
        hilo.join(timeout=3)


def test_peticion_anthropic_vigente_y_refusal():
    cfg = config.construir_configuracion({"ANTHROPIC_API_KEY": "sk-ant-test"})
    assert cfg.llm_provider == "anthropic" and cfg.llm_model == "claude-opus-5-5"
    prompt = llm.MensajePrompt(system_prompt="s", user_prompt="u")
    url, headers, payload = llm.construir_peticion_llm(prompt, "anthropic", cfg.llm_model, cfg.llm_api_key)
    assert url.endswith("/v1/messages") and headers["x-api-key"] == "sk-ant-test"
    assert "temperature" not in payload and payload["output_config"] == {"effort": "low"}
    texto, t_in, t_out = llm.parsear_respuesta_llm(
        {"content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": "Hola"}],
         "usage": {"input_tokens": 10, "output_tokens": 5}}, "anthropic")
    assert (texto, t_in, t_out) == ("Hola", 10, 5)
    with pytest.raises(llm.ErrorProveedorLLM):
        llm.parsear_respuesta_llm({"stop_reason": "refusal", "content": []}, "anthropic")
