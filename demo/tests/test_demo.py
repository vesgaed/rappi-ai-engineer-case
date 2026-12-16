"""Pruebas del simulador de la demo. Todas corren sin red."""

from __future__ import annotations

import hashlib
import json
import math
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _rutas  # noqa: E402
import aprendizaje  # noqa: E402
import calibracion  # noqa: E402
import ciudad_b  # noqa: E402
import config as config_agente  # noqa: E402
import mundo as mundo_mod  # noqa: E402
import reglas  # noqa: E402
import servidor  # noqa: E402
from bot import BotTelegram  # noqa: E402
from simulacion import ErrorDecision, Simulacion  # noqa: E402


@pytest.fixture(scope="module")
def refs():
    return reglas.cargar_referencias()


@pytest.fixture(scope="module")
def cal():
    return calibracion.calcular_calibracion()


def _decidir_todo(sim: Simulacion, eleccion: str) -> None:
    for d in sim.pendientes():
        opcion = d["opciones"][0] if eleccion == "si" else d["opciones"][1]
        if d["tipo"] == "PRE_ALERTA_MONITOREO":
            opcion = "subir_ya" if eleccion == "si" else "vigilar"
        sim.decidir(d["id"], opcion, "Ana")


def _correr(sim: Simulacion, eleccion: str) -> Simulacion:
    while not sim.terminada:
        _decidir_todo(sim, eleccion)
        sim.avanzar()
    return sim


# ---------------------------------------------------------------------------- mundo
def test_misma_semilla_mismo_mundo(refs, cal):
    a, b = mundo_mod.sortear_mundo(refs, cal, 42), mundo_mod.sortear_mundo(refs, cal, 42)
    assert a == b
    assert mundo_mod.sortear_mundo(refs, cal, 43).d_zona != a.d_zona
    ts = pd.Timestamp("2026-12-15 12:00")
    assert mundo_mod.ruido_log(a, "Santiago", ts, 3) == mundo_mod.ruido_log(b, "Santiago", ts, 3)


def test_mundo_dentro_de_la_incertidumbre_del_modulo1(refs, cal):
    for semilla in range(20):
        m = mundo_mod.sortear_mundo(refs, cal, semilla)
        for zona, d in m.d_zona.items():
            media = refs.sensibilidad.loc[zona, "d_repartidores"]
            assert abs(d - media) <= 1.645 * cal.sd_flota[zona] + 1e-9
        assert cal.k_ic90[0] <= m.k <= cal.k_ic90[1]
        assert 0.6 <= m.confiabilidad_3h <= 0.9


def test_calibracion_se_mide_de_los_datos(cal):
    assert 0.05 < cal.sigma_tormenta < 0.3 and 0.05 < cal.sigma_hora < 0.3
    assert len(cal.sd_flota) == 14 and all(0 < v < 0.2 for v in cal.sd_flota.values())


# ---------------------------------------------------------------------------- mismo código que se entrega
def test_primera_ronda_da_la_misma_salida_2c_del_modulo2(refs, cal):
    sim = Simulacion(refs, cal, "frente_sur", 7, confiabilidad=1.0)
    santiago = next(d for d in sim.decisiones if d["zonas"] == ["Santiago"])
    alerta = santiago["alertas"][0]
    assert (alerta["earnings_actual_mxn"], alerta["earnings_recomendado_mxn"]) == (55, 62)
    assert alerta["aplicar_desde"] == "2026-12-15 16:00"
    assert santiago["texto"].startswith("[SIMULACIÓN]")


# ---------------------------------------------------------------------------- decisiones y resultado
def test_decision_cambia_el_resultado_solo_desde_aplicar_desde(refs, cal):
    sim = Simulacion(refs, cal, "libre", 7)
    sim.inyectar_lluvia("Santiago", 7.0, 3)            # 14:00, visto desde las 11:00: pre-aviso al momento
    assert any(d["zonas"] == ["Santiago"] and d["tipo"] == "PRE_ALERTA_MONITOREO" for d in sim.decisiones)
    sim.avanzar(forzar=True)                             # ronda 12:00: la lluvia está a +2 h, pasa a acción
    d = next(d for d in sim.decisiones if d["zonas"] == ["Santiago"] and d["tipo"] == "ACCION_INMEDIATA")
    assert d["alertas"][0]["aplicar_desde"] == "2026-12-15 14:00"
    sim.decidir(d["id"], "aprobar", "Ana")
    sim.avanzar()
    r13 = next(f for f in sim.resultados if f["zona"] == "Santiago" and f["hora"] == "13:00")
    assert r13["y"] is None and r13["ratio_con"] == r13["ratio_sin"] and r13["costo"] == 0
    _decidir_todo(sim, "no")
    sim.avanzar()
    r14 = next(f for f in sim.resultados if f["zona"] == "Santiago" and f["hora"] == "14:00")
    assert r14["y"] == d["alertas"][0]["earnings_recomendado_mxn"]
    assert r14["ratio_con"] < r14["ratio_sin"] and r14["costo"] > 0


def test_contrafactual_usa_el_mismo_ruido(refs, cal):
    sim = _correr(Simulacion(refs, cal, "tormenta_pico", 3, confiabilidad=1.0), "no")
    assert sim.resultados and all(f["ratio_con"] == f["ratio_sin"] for f in sim.resultados)
    assert sim.marcador["mxn_gastados"] == 0


def test_aprobar_evita_saturaciones_con_costo(refs, cal):
    sim = _correr(Simulacion(refs, cal, "tormenta_pico", 3, confiabilidad=1.0), "si")
    m = sim.marcador
    assert m["saturadas_sin"] > m["saturadas_con"] and m["evitadas"] > 0 and m["mxn_gastados"] > 0


def test_pronostico_que_se_cae_no_gasta(refs, cal):
    sim = _correr(Simulacion(refs, cal, "pronostico_se_cae", 5), "no")
    assert any(d["tipo"] == "PRE_ALERTA_MONITOREO" for d in sim.decisiones)
    assert sim.marcador["mxn_gastados"] == 0 and sim.marcador["horas_con_lluvia"] == 0
    assert sim.creencias.llegadas_3h[1] > 0


def test_primera_pulsacion_gana_y_zona_asignada(refs, cal):
    sim = Simulacion(refs, cal, "tormenta_pico", 7)
    d1, d2 = sim.decisiones[0], sim.decisiones[1]
    sim.decidir(d1["id"], "aprobar", "Ana")
    with pytest.raises(ErrorDecision, match="Ya se decidió"):
        sim.decidir(d1["id"], "no", "Luis")
    sim.asignar("Ana", d2["zonas"])
    with pytest.raises(ErrorDecision, match="la decide Ana"):
        sim.decidir(d2["id"], "aprobar", "Luis")
    assert not sim.avanzar() and sim.pendientes()      # sin forzar, la simulación no cierra decisiones sola
    assert sim.avanzar(forzar=True)                    # ⏭: lo pendiente queda como no actuó
    assert all(d["estado"] != "pendiente" for d in sim.decisiones if d["ts_ref"].endswith("11:00"))


# ---------------------------------------------------------------------------- aprendizaje
def test_bayes_converge_al_valor_del_mundo():
    real, sigma_t, sigma_h = math.log1p(-0.30), 0.12, 0.13
    creencia = aprendizaje.Normal(math.log1p(-0.10), 0.2 ** 2)
    rng = __import__("numpy").random.default_rng(1)
    for _ in range(200):
        efecto = rng.normal(0, sigma_t)
        horas = [real + efecto + rng.normal(0, sigma_h) for _ in range(3)]
        creencia.actualizar(sum(horas) / 3, aprendizaje.var_tormenta(sigma_t, sigma_h, 3))
    assert abs(creencia.media - real) < 0.03 and creencia.tormentas == 200


def test_una_tormenta_larga_no_da_confianza_falsa():
    creencia = aprendizaje.Normal(0.0, 0.2 ** 2)
    creencia.actualizar(-0.3, aprendizaje.var_tormenta(0.12, 0.13, 100))
    assert math.sqrt(creencia.var) > 0.08     # el efecto de la tormenta no se promedia con más horas


def test_solo_aprende_de_lo_observado_y_separa_parametros(refs, cal):
    sin_pago = _correr(Simulacion(refs, cal, "tormenta_pico", 3, confiabilidad=1.0), "no")
    assert sin_pago.creencias.k.tormentas == 0
    assert sin_pago.creencias.zona["Centro"].tormentas == 1
    con_pago = _correr(Simulacion(refs, cal, "tormenta_pico", 3, confiabilidad=1.0), "si")
    assert con_pago.creencias.k.tormentas > 0
    assert con_pago.creencias.zona["Centro"].tormentas == 0     # todas sus horas con lluvia tuvieron pago


def test_motor_usa_lo_que_el_sistema_cree(refs, cal):
    creencias = aprendizaje.creencias_desde_modulo1(refs, cal)
    creencias.zona["Santiago"].media = math.log1p(-0.10)
    hoy = aprendizaje.refs_con_creencias(refs, creencias)
    assert hoy.sensibilidad.loc["Santiago", "d_repartidores"] == pytest.approx(-0.10)
    assert refs.sensibilidad.loc["Santiago", "d_repartidores"] != pytest.approx(-0.10)   # no muta el original


# ---------------------------------------------------------------------------- Ciudad B
def test_ciudad_b_promedia_muchas_ciudades_y_reporta_con_honestidad(refs, cal):
    parecida = ciudad_b.correr_ciudad_b(refs, cal, "parecida", 12, guardar=False)
    assert parecida["replicas"] >= 100
    assert parecida["tormentas_en_que_monterrey_es_mejor"] == list(range(1, 13))   # a priori bien centrado
    distinta = ciudad_b.correr_ciudad_b(refs, cal, "distinta", 30, guardar=False)
    serie = distinta["serie"]
    assert serie[-1]["con_monterrey"] < serie[0]["con_monterrey"]                 # los datos propios corrigen
    assert abs(serie[-1]["con_monterrey"] - serie[-1]["sin_informacion"]) < 0.005  # y el arranque deja de importar
    for f in serie:
        assert f["con_monterrey_p10"] <= f["con_monterrey"] <= f["con_monterrey_p90"]


def test_ventaja_persistente_excluye_la_tormenta_cero_y_los_cruces_que_se_revierten():
    assert ciudad_b._primera_ventaja_persistente([1, 5, 4, 3], [0, 6, 3, 2]) == 2
    assert ciudad_b._primera_ventaja_persistente([1, 5, 4, 3], [0, 4, 5, 4]) is None


# ---------------------------------------------------------------------------- bot
class TelegramFalso:
    def __init__(self):
        self.llamadas: list[tuple[str, dict]] = []

    def __call__(self, url, payload, timeout=0):
        metodo = url.rsplit("/", 1)[-1]
        self.llamadas.append((metodo, payload))
        return {"ok": True, "result": {"message_id": 100 + len(self.llamadas)}}


@pytest.fixture()
def demo(refs, cal):
    cfg = config_agente.construir_configuracion({})
    return servidor.Demo(refs, cal, cfg, clave="clave-prueba", escenario="tormenta_pico", semilla=7)


def test_bot_tarjeta_con_botones_y_una_sola_aprobacion(demo):
    falso = TelegramFalso()
    bot = BotTelegram("TOKEN", "-100", demo, http_post=falso)
    demo.bot = bot
    for salida in demo.tomar_salidas():
        bot.procesar_salida(salida)
    tarjetas = [p for m, p in falso.llamadas if m == "sendMessage" and "reply_markup" in p]
    assert len(tarjetas) == 4                       # 3 individuales + 1 consolidado
    data = tarjetas[0]["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    cb = {"update_id": 1, "callback_query": {"id": "q1", "data": data, "from": {"first_name": "Ana"}}}
    bot.procesar_update(cb)
    assert falso.llamadas[-1][0] == "answerCallbackQuery" and falso.llamadas[-1][1]["show_alert"] is False
    bot.procesar_update({"update_id": 2, "callback_query": {"id": "q2", "data": data, "from": {"first_name": "Luis"}}})
    assert falso.llamadas[-1][1]["show_alert"] is True and "Ya se decidió" in falso.llamadas[-1][1]["text"]
    for salida in demo.tomar_salidas():
        bot.procesar_salida(salida)
    assert falso.llamadas[-1][0] == "editMessageText" and "Aprobado por Ana" in falso.llamadas[-1][1]["text"]
    assert "TOKEN" not in json.dumps([p for _, p in falso.llamadas])


def test_bot_rechaza_zona_asignada_a_otra_persona(demo):
    falso = TelegramFalso()
    bot = BotTelegram("TOKEN", "-100", demo, http_post=falso)
    d = demo.sim.decisiones[1]
    demo.sim.asignar("Ana", d["zonas"])
    bot.procesar_update({"update_id": 5, "callback_query": {"id": "q", "data": f"{d['id']}|aprobar", "from": {"first_name": "Luis"}}})
    assert falso.llamadas[-1][1]["show_alert"] is True and "la decide Ana" in falso.llamadas[-1][1]["text"]
    assert demo.sim.decision(d["id"])["estado"] == "pendiente"


# ---------------------------------------------------------------------------- servidor
def _pedir(url: str, datos: dict | None = None, clave: str | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=None if datos is None else json.dumps(datos).encode(),
                                 headers={"Content-Type": "application/json", **({"X-Demo-Clave": clave} if clave else {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_servidor_estado_y_permisos(demo):
    srv = servidor.crear_servidor(demo, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        estado, e = _pedir(base + "/api/estado")
        assert estado == 200 and e["hora"] == "11:00" and e["presentador"] is False
        assert _pedir(base + "/api/accion", {"accion": "iniciar"})[0] == 403
        assert _pedir(base + "/api/accion", {"accion": "iniciar"}, clave="mala")[0] == 403
        assert _pedir(base + "/api/accion", {"accion": "iniciar"}, clave="clave-prueba")[0] == 200
        assert _pedir(base + "/api/accion", {"accion": "inyectar", "zona": "Centro", "mm": 5, "en_horas": 1, "nombre": "Ana"})[0] == 400
        assert _pedir(base + "/api/modulos")[0] == 200
        assert _pedir(base + "/api/guardrail", {"que_esperar": "x", "por_que_actuar": "y"})[0] == 200
    finally:
        srv.shutdown()


def test_sin_clave_el_panel_local_controla(refs, cal):
    cfg = config_agente.construir_configuracion({})
    abierto = servidor.Demo(refs, cal, cfg, clave="", escenario="tormenta_pico", semilla=7)
    assert abierto.es_presentador(None) and abierto.es_presentador("cualquiera")
    assert abierto.accion({"accion": "iniciar"}, abierto.es_presentador(None)) == {"ok": True}


def test_envio_de_ejemplo_corre_el_agente_con_tormenta_simulada(demo, monkeypatch):
    with pytest.raises(servidor.ErrorDecision, match="TELEGRAM"):
        demo.accion({"accion": "envio_ejemplo"}, True)       # sin credenciales no intenta enviar
    comandos = []

    class Resultado:
        returncode, stdout, stderr = 0, "enviado", ""

    monkeypatch.setattr(servidor.subprocess, "run", lambda cmd, **kw: comandos.append(cmd) or Resultado())
    demo._envio_real("ejemplo")
    demo._envio_real("clima_ahora")
    assert {"--enviar", "--demo", "--limpiar-memoria"} <= set(comandos[0]) and "--confirmar-sin-riesgo" not in comandos[0]
    assert {"--enviar", "--confirmar-sin-riesgo", "--sin-memoria"} <= set(comandos[1]) and "--demo" not in comandos[1]
    assert demo.envio_real["estado"] == "enviado"


# ---------------------------------------------------------------------------- aislamiento
def _huellas() -> dict[str, str]:
    huellas = {}
    for carpeta in ("modulo1_diagnostico/data", "modulo2_motor_alertas/data", "modulo3_agente_telegram/data"):
        for ruta in sorted((_rutas.REPO_DIR / carpeta).rglob("*")):
            if ruta.is_file():
                huellas[str(ruta)] = hashlib.sha256(ruta.read_bytes()).hexdigest()
    return huellas


def test_simulacion_y_ciudad_b_no_tocan_los_datos_de_los_modulos(refs, cal):
    antes = _huellas()
    _correr(Simulacion(refs, cal, "lluvia_larga", 9), "si")
    _correr(Simulacion(refs, cal, "frente_sur", 9), "no")
    ciudad_b.correr_ciudad_b(refs, cal, "distinta", 5, guardar=True)
    assert _huellas() == antes
    assert (_rutas.DATOS_SIMULADOS / "ciudad_b" / "ciudad_b_distinta.json").exists()


# ---------------------------------------------------------------------------- pagos y sesiones
def test_consolidado_no_paga_pre_alertas_y_nunca_paga_doble(refs, cal):
    for escenario in ("frente_sur", "tormenta_pico", "lluvia_larga"):
        sim = _correr(Simulacion(refs, cal, escenario, 7), "si")
        por_zona: dict[str, list] = {}
        for pago in sim.pagos:
            for otro in por_zona.get(pago["zona"], []):
                assert pago["hasta"] < otro["desde"] or otro["hasta"] < pago["desde"]
            por_zona.setdefault(pago["zona"], []).append(pago)
        pre = [a["zona"] for d in sim.decisiones if d["tipo"] == "CONSOLIDADO" for a in d["alertas"]
               if a["tipo_alerta"] != "ACCION_INMEDIATA"]
        accion = {a["zona"] for d in sim.decisiones for a in d["alertas"] if a["tipo_alerta"] == "ACCION_INMEDIATA"}
        assert all(z in accion for z in pre if z in por_zona)   # solo hay pago si hubo una acción inmediata


def test_pago_se_renueva_mientras_sigue_lloviendo(refs, cal):
    sim = _correr(Simulacion(refs, cal, "lluvia_larga", 7, confiabilidad=1.0), "si")
    filas = {}
    for f in sim.resultados:
        filas.setdefault(f["zona"], []).append(f)
    renovadas = 0
    for lista in filas.values():
        for antes, ahora in zip(lista, lista[1:]):
            if antes["y"] and ahora["lluvia_mm"] >= 0.5:
                assert ahora["y"], (ahora["zona"], ahora["hora"])
                renovadas += 1
    assert renovadas > 0


def test_k_aprende_una_vez_por_evento_de_ciudad(refs, cal):
    sim = _correr(Simulacion(refs, cal, "tormenta_pico", 3, confiabilidad=1.0), "si")
    assert sim.creencias.k.tormentas == 1


def test_tarjeta_de_una_simulacion_anterior_no_decide(refs, cal):
    vieja = Simulacion(refs, cal, "tormenta_pico", 7)
    nueva = Simulacion(refs, cal, "tormenta_pico", 7)
    with pytest.raises(ErrorDecision, match="simulación anterior"):
        nueva.decidir(vieja.decisiones[0]["id"], "aprobar", "Ana")


def test_servidor_rechaza_cuerpos_invalidos_sin_caerse(demo):
    import http.client
    srv = servidor.crear_servidor(demo, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for cabeceras, cuerpo in (({"Content-Length": "-1"}, b""), ({"Content-Length": "abc"}, b""),
                                  ({"Content-Length": "999999"}, b""), ({"Content-Length": "2", "X-Demo-Clave": "clavé-ñ"}, b"{}")):
            con = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
            con.putrequest("POST", "/api/accion")
            for k, v in cabeceras.items():
                con.putheader(k, v.encode("utf-8") if k == "X-Demo-Clave" else v)
            con.endheaders()
            con.send(cuerpo)
            assert con.getresponse().status in (400, 403, 413)
            con.close()
    finally:
        srv.shutdown()


def test_el_reloj_avanza_aunque_haya_decisiones_pendientes(demo):
    assert demo.sim.pendientes()                       # la tormenta del pico deja tarjetas a las 11:00
    hora = demo.sim.reloj
    demo.corriendo = True
    demo.ultimo_avance -= servidor.SEGUNDOS_POR_HORA + 1
    demo.tick()
    assert demo.sim.reloj == hora + pd.Timedelta(hours=1)
    assert all(d["estado"] == "sin_respuesta" for d in demo.sim.decisiones if d["ts_ref"].endswith("11:00"))


def test_lluvia_inyectada_a_una_hora_se_evalua_al_momento(refs, cal):
    sim = Simulacion(refs, cal, "libre", 7)
    antes = len(sim.decisiones)
    sim.inyectar_lluvia("Santiago", 8.0, 1)          # cae en la hora siguiente: la próxima ronda ya no la vería
    assert len(sim.decisiones) > antes
    assert any("Santiago" in d["zonas"] for d in sim.decisiones[antes:])
    sim.inyectar_lluvia("Santiago", 8.0, 2)          # misma zona y evento: la memoria no repite
    assert sum("Santiago" in d["zonas"] for d in sim.decisiones) == 1


def test_resultado_muestra_pedidos_y_repartidores(refs, cal):
    sim = Simulacion(refs, cal, "libre", 7)
    sim.inyectar_lluvia("Santiago", 8.0, 1)
    sim.avanzar(forzar=True)
    fila = [f for f in sim.resultados if f["zona"] == "Santiago"][-1]
    assert fila["pedidos"] > 0 and fila["rep_con"] > 0 and fila["rep_sin"] > 0
    assert "repartidores" in sim.feed[-1]["texto"] or any("repartidores" in x["texto"] for x in sim.feed if x["tipo"] == "resultado")


def test_demo_guiada_tormenta_y_falso_positivo(demo):
    demo.sim = Simulacion(demo.refs, demo.cal, "libre", 7)
    demo._accion_presentador("guia_tormenta", {"zona": "Santiago"})
    accion = [d for d in demo.sim.decisiones if d["zonas"] == ["Santiago"]]
    assert len(accion) == 1 and accion[0]["tipo"] == "ACCION_INMEDIATA"    # dos horas de lluvia, un solo aviso
    demo._accion_presentador("guia_falso", {"zona": "Centro"})
    pre = [d for d in demo.sim.decisiones if d["zonas"] == ["Centro"]]
    assert pre and pre[0]["tipo"] == "PRE_ALERTA_MONITOREO"                # a 3 h solo vigila, no gasta
    demo._accion_presentador("saltar", {})
    assert not [d for d in demo.sim.decisiones if "Centro" in d["zonas"] and d["tipo"] == "ACCION_INMEDIATA"]
    e = demo.sim.estado_publico()
    assert e["historial"]["Santiago"] and e["base_ahora"]["Santiago"]["repartidores"] > 0
    assert "alerta_por_zona" in e["decisiones"][0]
