"""Tests del ETL, la asignación geográfica y las definiciones. Ejecutar desde la raíz del repo: python -m pytest -q"""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import etl  # noqa: E402
import metricas  # noqa: E402
from zonas import asignar_zona  # noqa: E402


@pytest.fixture(scope="module")
def tablas_normalizadas():
    return etl.normalizar(etl.leer_fuentes())


@pytest.fixture(scope="module")
def salida(tmp_path_factory):
    operaciones, catalogo, poligonos, _ = etl.run_etl(destino=tmp_path_factory.mktemp("processed"))
    return operaciones, catalogo, poligonos


# ---------------------------------------------------------------- Normalización
def test_coma_decimal_se_convierte_a_float():
    crudo = pd.DataFrame({"EARNINGS": ["54,4", "60"], "PRECIPITATION_MM": ["0,0000", "10,3"]})
    limpio = etl.componer(etl.snake_case, etl.a_decimal("earnings", "precipitation_mm"))(crudo)
    assert limpio["earnings"].tolist() == [54.4, 60.0]
    assert limpio["precipitation_mm"].tolist() == [0.0, 10.3]


def test_normalizacion_no_modifica_la_entrada():
    crudo = pd.DataFrame({"ZONE_NAME": [" Centro "], "ZONE_ID": ["919"], "GEOMETRY_WKT": ["POINT (0 0)"]})
    copia = crudo.copy()
    etl.normalizar_poligonos(crudo)
    pd.testing.assert_frame_equal(crudo, copia)


def test_tipos_normalizados(tablas_normalizadas):
    ops = tablas_normalizadas["operaciones"]
    assert pd.api.types.is_integer_dtype(ops["orders"])
    assert pd.api.types.is_float_dtype(ops["earnings"])
    assert pd.api.types.is_datetime64_any_dtype(ops["date"])
    assert "zone" in tablas_normalizadas["poligonos"].columns   # ZONE_NAME unificado a zone


# ---------------------------------------------------------------- Validación
def test_auditoria_pasa_con_datos_originales(tablas_normalizadas):
    etl.exigir(etl.auditar(tablas_normalizadas))


def test_auditoria_detecta_repartidores_en_cero(tablas_normalizadas):
    malas = dict(tablas_normalizadas, operaciones=tablas_normalizadas["operaciones"].assign(connected_rt=0))
    with pytest.raises(ValueError, match="0 repartidores"):
        etl.exigir(etl.auditar(malas))


# ---------------------------------------------------------------- Salida del ETL
def test_tabla_operacional_completa(salida):
    operaciones, catalogo, poligonos = salida
    assert len(operaciones) == 30 * 24 * 14
    assert operaciones.isna().sum().sum() == 0
    assert len(catalogo) == len(poligonos) == 14


def test_poligonos_truncados_quedan_reparados(salida):
    _, catalogo, _ = salida
    areas = catalogo.set_index("zone")["area_km2"]
    assert areas["Santiago"] == pytest.approx(29.56, abs=0.05)
    assert areas["Carretera Nacional"] == pytest.approx(52.22, abs=0.05)


def test_centroides_asignados_a_su_zona(salida):
    _, catalogo, poligonos = salida
    assert etl.validar_centroides(catalogo, poligonos)["correcto"].all()


def test_punto_lejano_queda_fuera(salida):
    _, _, poligonos = salida
    geometrias = [(f.zone_id, f.zone, etl.wkt.loads(f.geometry_wkt)) for f in poligonos.itertuples()]
    assert asignar_zona(19.43, -99.13, geometrias) == (None, "fuera")  # Ciudad de México


def test_regimenes_respetan_umbrales_del_caso():
    ratios = pd.Series([0.49, 0.5, 0.9, 1.2, 1.8, 1.81])
    assert etl.clasificar_ratio(ratios).tolist() == [
        "<0.5 Sobre-oferta", "0.5-0.9 Holgura", "0.9-1.2 Saludable",
        "0.9-1.2 Saludable", "1.2-1.8 Alerta", ">1.8 Saturación",
    ]


# ---------------------------------------------------------------- Definiciones (metricas.py)
def test_ratio_agregado_no_es_promedio_de_ratios():
    df = pd.DataFrame({"orders": [2, 100], "connected_rt": [1, 100]})
    assert metricas.ratio_agregado(df) == pytest.approx(102 / 101)


def test_pedidos_en_riesgo_y_deficit():
    df = pd.DataFrame({"orders": [100, 10], "connected_rt": [50, 20], "precipitation_mm": [0, 0]})
    df = metricas.agregar_metricas(df)
    assert df["pedidos_en_riesgo"].tolist() == [40, 0]
    assert df["deficit_rt"].iloc[0] == pytest.approx(100 / 1.2 - 50)


def test_eventos_lluvia_consecutivos():
    df = pd.DataFrame({
        "date": ["d1"] * 5 + ["d2"],
        "hour": [10, 11, 12, 13, 14, 10],
        "precipitation_mm": [0, 2, 3, 0, 1, 1],
    })
    eventos = metricas.identificar_eventos_lluvia(df)["evento_id"].tolist()
    assert eventos[1] == eventos[2]                  # horas consecutivas = mismo evento
    assert eventos[4] != eventos[2]                  # se cortó en la hora 13
    assert eventos[5] != eventos[4]                  # otro día = otro evento
    assert pd.isna(eventos[0]) and pd.isna(eventos[3])
