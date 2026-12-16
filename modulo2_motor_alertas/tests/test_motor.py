"""Tests unitarios y de integración offline para el Módulo 2 (Motor de Alertas)."""

from __future__ import annotations

import re
import sys
import urllib.error
from pathlib import Path

import pandas as pd
import pytest

MODULO2_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULO2_DIR))
sys.path.insert(0, str(MODULO2_DIR / "src"))

import clima  # noqa: E402
from zonas import asignar_zona  # noqa: E402,F401
import deduplicacion  # noqa: E402
import motor  # noqa: E402
import reglas  # noqa: E402


def _construir_pronostico_base(momento_ref: str, lluvia_por_zona_offset: dict[str, dict[int, float]]) -> pd.DataFrame:
    catalogo = clima.cargar_centroides()
    ref_ts = pd.Timestamp(momento_ref).floor("h")
    filas = []
    for row in catalogo.itertuples():
        for offset in (1, 2, 3):
            ts = ref_ts + pd.Timedelta(hours=offset)
            mm = float(lluvia_por_zona_offset.get(row.zone, {}).get(offset, 0.0))
            filas.append({
                "zone": row.zone,
                "timestamp": ts,
                "date": ts.strftime("%Y-%m-%d"),
                "hour": int(ts.hour),
                "day_type": "Fin de semana" if ts.day_of_week >= 5 else "Semana laboral",
                "precipitation_mm": mm,
                "lat_consulta": row.latitude_center,
                "lon_consulta": row.longitude_center,
                "lat_api": row.latitude_center,
                "lon_api": row.longitude_center,
                "metodo_mapeo": "dentro",
                "distancia_grilla_km": 0.0,
                "fuente": "test",
            })
    return pd.DataFrame(filas)


def _fake_open_meteo(lluvia_por_zona: dict, desplazamiento=(0.0, 0.0), horas=("2026-12-15T15:00", "2026-12-15T16:00")):
    """Simula Open-Meteo: responde una serie por cada coordenada pedida, ajustada a su 'grilla'."""
    geometrias = clima.cargar_geometrias()

    def http_get(url: str, timeout: float = 10.0):
        lats = [float(v) for v in re.search(r"latitude=([^&]+)", url).group(1).replace("%2C", ",").split(",")]
        lons = [float(v) for v in re.search(r"longitude=([^&]+)", url).group(1).replace("%2C", ",").split(",")]
        respuestas = []
        for lat, lon in zip(lats, lons):
            celda = (round(lat + desplazamiento[0], 2), round(lon + desplazamiento[1], 2))
            zona, _ = clima.asignar_zona(celda[0], celda[1], geometrias)
            mm = lluvia_por_zona.get(zona, 0.0)
            respuestas.append({"latitude": celda[0], "longitude": celda[1],
                               "hourly": {"time": list(horas), "precipitation": [0.0, mm]}})
        return respuestas
    return http_get


def test_coordenadas_devueltas_por_el_api_se_mapean_con_poligonos():
    catalogo = clima.cargar_centroides()
    llamadas = []

    def espia(url, timeout=10.0):
        llamadas.append(url)
        return _fake_open_meteo({"Santiago": 2.5}, desplazamiento=(0.01, -0.01))(url, timeout)

    df, _ = clima.obtener_pronostico_open_meteo(catalogo=catalogo, http_get=espia)
    assert len(llamadas) == 1                                      # una sola petición batch
    assert df["zone"].nunique() == 14 and len(df) == 28
    assert (df["puntos_api"] >= 1).all()
    assert df[(df["zone"] == "Santiago") & (df["hour"] == 15)]["precipitation_mm"].iloc[0] == 2.5
    assert df[(df["zone"] != "Santiago")]["precipitation_mm"].max() == 0.0
    assert "poligono" in set(df["metodo_mapeo"])


def test_error_api_reintenta_y_falla_limpio(monkeypatch):
    llamadas = {"n": 0}
    monkeypatch.setattr(clima.time, "sleep", lambda *_: None)

    def failing_http_get(url: str, timeout: float = 10.0):
        llamadas["n"] += 1
        raise urllib.error.URLError("timeout de red simulado")

    with pytest.raises(clima.ErrorClimaAPI, match="tras 3 intentos"):
        clima.obtener_pronostico_open_meteo(http_get=failing_http_get)
    assert llamadas["n"] == 3


def test_umbrales_diferenciados_fuera_de_pico():
    momento_ref = "2026-12-15 15:00"
    df = _construir_pronostico_base(
        momento_ref,
        {
            "Santiago": {1: 2.5},  # Crítica: dispara desde 0.5 mm/h incluso fuera de pico
            "Centro": {1: 2.5},    # Normal: umbral fuera de pico es 5.0 mm/h (no debe disparar)
        },
    )
    alertas = reglas.evaluar_pronostico(df, pd.Timestamp(momento_ref))
    zonas = [a["zona"] for a in alertas]
    assert "Santiago" in zonas
    assert "Centro" not in zonas


def test_filtro_madrugada_evita_trampa_3am():
    momento_ref = "2026-12-15 02:00"
    catalogo = clima.cargar_centroides()
    lluvia = {z: {1: 8.0, 2: 8.0} for z in catalogo["zone"]}
    df = _construir_pronostico_base(momento_ref, lluvia)
    alertas = reglas.evaluar_pronostico(df, pd.Timestamp(momento_ref))
    assert alertas == []


def test_calculo_exacto_earnings_x_a_y():
    momento_ref = "2026-12-15 15:00"
    df = _construir_pronostico_base(momento_ref, {"Santiago": {1: 7.2}})
    alertas = reglas.evaluar_pronostico(df, pd.Timestamp(momento_ref))
    assert len(alertas) == 1
    alerta = alertas[0]
    assert alerta["zona"] == "Santiago"
    # Santiago es zona Crítica: con >= 2 mm/h el nivel mínimo es ALTO aunque el ratio quede en MEDIO.
    assert alerta["riesgo"] == "ALTO"
    assert alerta["ratio_proyectado"] == pytest.approx(1.59, abs=0.01)
    assert alerta["earnings_actual_mxn"] == 55
    assert alerta["earnings_recomendado_mxn"] == 61
    # Con el pago recomendado el ratio vuelve a la banda saludable (1.2).
    assert alerta["ratio_con_accion"] == pytest.approx(1.2, abs=0.03)
    assert alerta["zonas_secundarias"] == ["Carretera Nacional", "Santa Catarina"]


def test_horizonte_3h_genera_pre_alerta_sin_gasto_inmediato():
    momento_ref = "2026-12-15 15:00"
    df = _construir_pronostico_base(
        momento_ref,
        {
            "Santiago": {1: 6.0},  # t+1 -> ACCION_INMEDIATA
            "Centro": {3: 6.0},    # solo en t+3 (18:00, fuera de pico) -> PRE_ALERTA_MONITOREO
        },
    )
    # A las 18:00 en Centro con >5 mm/h: verificamos si dispara en t+3 (18:00 tiene ratio_base 0.85 -> con 5-8 mm sube)
    # Usamos 19:00 como t+3 (momento_ref 16:00) para asegurar disparo claro en hora pico
    momento_ref_pico = "2026-12-15 16:00"
    df = _construir_pronostico_base(
        momento_ref_pico,
        {
            "Santiago": {1: 6.0},  # 17:00 (+1h) -> ACCION_INMEDIATA
            "Centro": {3: 6.0},    # 19:00 (+3h) -> PRE_ALERTA_MONITOREO
        },
    )
    alertas = {a["zona"]: a for a in reglas.evaluar_pronostico(df, pd.Timestamp(momento_ref_pico))}
    assert alertas["Santiago"]["tipo_alerta"] == "ACCION_INMEDIATA"
    assert alertas["Centro"]["tipo_alerta"] == "PRE_ALERTA_MONITOREO"
    assert "pre-alerta (3h)" in alertas["Centro"]["accion_recomendada"]


def test_deduplicacion_suprime_repetida_y_permite_escalamiento(tmp_path):
    ruta_estado = tmp_path / "estado_alertas.json"
    ruta_log = tmp_path / "motor.jsonl"
    t0 = pd.Timestamp("2026-12-15 15:00")

    alerta_media = [{
        "zona": "Centro",
        "riesgo": "MEDIO",
        "tipo_alerta": "ACCION_INMEDIATA",
        "precipitacion_esperada_mm": 1.2,
        "ratio_proyectado": 1.65,
        "earnings_actual_mxn": 69,
        "earnings_recomendado_mxn": 79,
        "es_escalamiento": False,
    }]
    emitidas1, sup1 = deduplicacion.filtrar_y_registrar_alertas(
        alerta_media, momento_ref=t0, ruta_estado=ruta_estado, ruta_log=ruta_log
    )
    assert len(emitidas1) == 1 and len(sup1) == 0

    # 30 minutos después, misma severidad -> se suprime
    emitidas2, sup2 = deduplicacion.filtrar_y_registrar_alertas(
        alerta_media, momento_ref=t0 + pd.Timedelta(minutes=30), ruta_estado=ruta_estado, ruta_log=ruta_log
    )
    assert len(emitidas2) == 0 and len(sup2) == 1

    # 60 minutos después, empeora a ALTO -> sí se emite como escalamiento
    alerta_alta = [dict(alerta_media[0], riesgo="ALTO", ratio_proyectado=2.10, earnings_recomendado_mxn=89)]
    emitidas3, sup3 = deduplicacion.filtrar_y_registrar_alertas(
        alerta_alta, momento_ref=t0 + pd.Timedelta(minutes=60), ruta_estado=ruta_estado, ruta_log=ruta_log
    )
    assert len(emitidas3) == 1 and emitidas3[0]["es_escalamiento"] is True
    assert len(sup3) == 0
    assert len(ruta_log.read_text(encoding="utf-8").splitlines()) == 3


def test_backtesting_tormenta_historica_8_marzo(tmp_path):
    res = motor.ejecutar_motor(
        fecha_historica="2024-03-08 11:00",
        usar_dedup=False,
        ruta_log=tmp_path / "backtest.jsonl",
    )
    assert res["total_zonas_evaluadas"] == 14
    assert len(res["alertas_emitidas"]) == 14
    assert res["alertas_emitidas"][0]["zona"] == "Santiago"
    assert res["alertas_emitidas"][0]["riesgo"] == "CRÍTICO"


def test_justificacion_umbrales_pdf_y_md_validos():
    ruta_pdf = MODULO2_DIR / "justificacion_umbrales.pdf"
    ruta_md = MODULO2_DIR / "justificacion_umbrales.md"
    assert ruta_pdf.exists(), "Falta justificacion_umbrales.pdf"
    assert ruta_md.exists(), "Falta justificacion_umbrales.md"

    pdf_bytes = ruta_pdf.read_bytes()
    assert pdf_bytes.startswith(b"%PDF-")
    paginas = len(re.findall(rb"/Type\s*/Page\b", pdf_bytes))
    assert paginas == 1, f"justificacion_umbrales.pdf debe medir 1 página exacta, tiene {paginas}"

    md_txt = ruta_md.read_text(encoding="utf-8")
    for seccion in ("2a", "2b.1", "2b.2", "2b.3", "2b.4", "2c"):
        assert seccion in md_txt, f"Falta sección {seccion} en justificacion_umbrales.md"


def test_escenarios_simulacion_y_lluvia_personalizada(tmp_path):
    res_falsa = motor.ejecutar_motor(
        modo="demo",
        escenario="llovizna_falsa_alarma",
        usar_dedup=False,
        ruta_log=tmp_path / "falsa.jsonl",
    )
    assert res_falsa["alertas_emitidas"] == []

    res_pico = motor.ejecutar_motor(
        modo="demo",
        escenario="tormenta_pico",
        usar_dedup=False,
        ruta_log=tmp_path / "pico.jsonl",
    )
    assert len(res_pico["alertas_emitidas"]) >= 4
    assert any(a["riesgo"] == "CRÍTICO" for a in res_pico["alertas_emitidas"])

    parsed = clima.parsear_lluvia_personalizada("Santiago=0,7.2,0", zonas_validas={"Santiago", "Centro"})
    assert parsed == {"Santiago": {1: 0.0, 2: 7.2, 3: 0.0}}


def test_formula_independiente_coincide_con_el_motor():
    """Recalcula ratio y Y a mano desde las tablas del Módulo 1 y compara con el motor."""
    refs = reglas.cargar_referencias()
    base = refs.base_operativa.loc[("Santiago", 16, "Semana laboral")]
    sens = refs.sensibilidad.loc["Santiago"]
    tramo = refs.efecto_bin.loc["5-8"]
    d_rt = (1 + sens["d_repartidores"]) * (1 + tramo["d_repartidores"]) / (1 + refs.d_rt_media) - 1
    pedidos = base["pedidos_base"] * (1 + tramo["d_pedidos"])
    ratio = pedidos / (base["repartidores_base"] * (1 + d_rt))
    y = base["tarifa_base"] + (pedidos / (1.2 * base["repartidores_base"]) - 1 - d_rt) / refs.k
    df = _construir_pronostico_base("2026-12-15 15:00", {"Santiago": {1: 7.2}})
    alerta = reglas.evaluar_pronostico(df, pd.Timestamp("2026-12-15 15:00"), refs)[0]
    assert alerta["ratio_proyectado"] == pytest.approx(ratio, abs=0.01)
    assert alerta["earnings_recomendado_mxn"] == round(y)


def test_x_es_la_tarifa_de_la_hora_en_que_empieza_el_pago():
    """El mensaje dice "de X a Y desde las HH:00": X tiene que ser la tarifa vigente a esa hora,
    no la de la hora más crítica que se usó para calcular Y."""
    refs = reglas.cargar_referencias()
    pron, ref = clima.obtener_pronostico_demo(escenario="frente_sur")
    for alerta in reglas.evaluar_pronostico(pron, ref, refs):
        if alerta["tipo_alerta"] != "ACCION_INMEDIATA":
            continue
        desde = pd.Timestamp(alerta["aplicar_desde"])
        dia = pron.loc[pron["zone"] == alerta["zona"], "day_type"].iloc[0]
        tarifa = refs.base_operativa.loc[(alerta["zona"], desde.hour, dia), "tarifa_base"]
        assert alerta["earnings_actual_mxn"] == round(tarifa)
        assert alerta["earnings_recomendado_mxn"] >= alerta["earnings_actual_mxn"] + reglas.PRIMA_MIN_MXN
        assert alerta["prima_mxn"] == alerta["earnings_recomendado_mxn"] - alerta["earnings_actual_mxn"]


def test_pago_con_tope_historico_y_ratio_con_accion():
    pron, ref = clima.obtener_pronostico_demo(escenario="tormenta_pico")
    alertas = reglas.evaluar_pronostico(pron, ref)
    santiago = next(a for a in alertas if a["zona"] == "Santiago")
    assert (santiago["ratio_proyectado"], santiago["earnings_actual_mxn"], santiago["earnings_recomendado_mxn"]) == (3.95, 56, 97)
    assert santiago["y_con_tope"] is True
    assert santiago["ratio_con_accion"] > 1.2          # el tope no alcanza para llegar a 1.2
    assert "máximo histórico" in santiago["accion_recomendada"]
    assert len(alertas) == 8 and all(a["riesgo"] == "CRÍTICO" for a in alertas)


def test_open_meteo_se_corre_una_hora():
    """Open-Meteo marca a las 16:00 la lluvia de 15:00-16:00: el motor debe evaluarla como hora 15."""
    df, _ = clima.obtener_pronostico_open_meteo(http_get=_fake_open_meteo({"Santiago": 6.0}))
    santiago = df[(df["zone"] == "Santiago") & (df["precipitation_mm"] > 0)]
    assert santiago["hour"].tolist() == [15]


def test_hora_en_curso_es_accion_inmediata():
    catalogo = clima.cargar_centroides()
    ref = pd.Timestamp("2026-12-15 13:00")
    filas = []
    for row in catalogo.itertuples():
        filas.append({"zone": row.zone, "timestamp": ref, "date": "2026-12-15", "hour": 13,
                      "day_type": "Semana laboral", "precipitation_mm": 7.0 if row.zone == "Santiago" else 0.0})
    alertas = reglas.evaluar_pronostico(pd.DataFrame(filas), ref)
    assert [a["zona"] for a in alertas] == ["Santiago"]
    assert alertas[0]["tipo_alerta"] == "ACCION_INMEDIATA" and alertas[0]["horizonte_horas"] == 0


def test_zona_critica_con_lluvia_es_al_menos_alto():
    assert reglas.clasificar_riesgo(1.40, "Crítica", 2.5) == "ALTO"
    assert reglas.clasificar_riesgo(1.40, "Crítica", 1.0) == "BAJO"
    assert reglas.clasificar_riesgo(1.60, "Crítica", 1.0) == "MEDIO"
    assert reglas.clasificar_riesgo(1.60, "Normal", 6.0) == "MEDIO"
    assert reglas.clasificar_riesgo(2.50, "Normal", 6.0) == "CRÍTICO"


SALIDA_2C_ESPERADA = """[Motor Rappi Monterrey | 2026-12-15 15:00 | fuente=demo | zonas=14/14 | lluvia_max_3h=7.2 mm/hr]
Alertas emitidas: 2

Zona: Santiago
Precipitación esperada: 7.2 mm/hr en las próximas 2 horas
Riesgo: ALTO (ratio proyectado ~1.7 basado en histórico)
Acción recomendada: subir earnings de 55 a 62 MXN desde las 16:00 (programarlo en los próximos 30 min)
Zonas secundarias a monitorear: Carretera Nacional, Santa Catarina
------------------------------------------------------------
Zona: Carretera Nacional
Precipitación esperada: 5.8 mm/hr en las próximas 2 horas
Riesgo: ALTO (ratio proyectado ~1.6 basado en histórico)
Acción recomendada: subir earnings de 54 a 61 MXN desde las 16:00 (programarlo en los próximos 30 min)
Zonas secundarias a monitorear: Santiago, Santa Catarina"""


def test_salida_2c_fija(tmp_path, capsys):
    """Fija la salida 2c del escenario frente_sur: cualquier cambio al motor que la altere debe ser deliberado."""
    resultado = motor.ejecutar_motor(escenario="frente_sur", limpiar_estado=True,
                                     ruta_estado=tmp_path / "estado.json", ruta_log=tmp_path / "log.jsonl")
    motor.imprimir_reporte(resultado)
    salida = "\n".join(l.rstrip() for l in capsys.readouterr().out.strip().splitlines())
    assert salida == SALIDA_2C_ESPERADA
