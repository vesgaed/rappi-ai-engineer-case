"""Integración climática (Open-Meteo) y mapeo geográfico WKT por zona operacional."""

from __future__ import annotations

import json
import logging
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

REPO_DIR = Path(__file__).resolve().parents[2]
MODULO1_DIR = REPO_DIR / "modulo1_diagnostico"
MODULO1_SRC = MODULO1_DIR / "src"
if str(MODULO1_SRC) not in sys.path:
    sys.path.insert(0, str(MODULO1_SRC))

from zonas import KM_POR_GRADO, asignar_zona, cargar_geometrias  # noqa: E402

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
ZONA_HORARIA_MTY = ZoneInfo("America/Monterrey")
RUTA_CATALOGO = MODULO1_DIR / "data" / "processed" / "zones_catalog_enriched.csv"
RUTA_OPS_HISTORICO = MODULO1_DIR / "data" / "processed" / "operations_hourly_enriched.csv"

COLUMNAS_PRONOSTICO = [
    "zone",
    "timestamp",
    "date",
    "hour",
    "day_type",
    "precipitation_mm",
    "puntos_api",      # celdas del API que cayeron dentro del polígono de la zona
    "metodo_mapeo",    # "poligono" o "centroide" (zona sin celdas propias)
    "fuente",
]
PASO_MALLA_GRADOS = 0.04  # ~4 km: 52 puntos de malla + 14 centroides por consulta


logger = logging.getLogger("rappi.modulo2.clima")


class ErrorClimaAPI(RuntimeError):
    """Error al consultar o parsear la respuesta del API de clima."""


def ahora_monterrey() -> pd.Timestamp:
    """Devuelve la hora actual en Monterrey como Timestamp naive."""
    return pd.Timestamp(datetime.now(ZONA_HORARIA_MTY).replace(tzinfo=None))


def cargar_centroides(ruta: Path = RUTA_CATALOGO) -> pd.DataFrame:
    """Carga las 14 zonas con sus coordenadas de centroide desde el catálogo del Módulo 1."""
    return pd.read_csv(ruta).sort_values("zone_id").reset_index(drop=True)


def mapear_coordenada_a_zona(
    lat: float,
    lon: float,
    geometrias: list | None = None,
) -> tuple[str | None, str]:
    """Asigna (lat, lon) a la zona operacional usando polígonos WKT y fallback <= 2 km."""
    if geometrias is None:
        geometrias = cargar_geometrias()
    return asignar_zona(lat, lon, geometrias)


def _distancia_aprox_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    return float((((lat1 - lat2) ** 2 + (lon1 - lon2) ** 2) ** 0.5) * KM_POR_GRADO)


def _http_get_json(url: str, timeout: float = 10.0) -> list | dict:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "rappi-alertas-monterrey/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, "status", 200)
        if status >= 500:
            raise ErrorClimaAPI(f"Open-Meteo respondió HTTP {status}")
        return json.loads(resp.read().decode("utf-8"))


def consultar_open_meteo_con_reintentos(
    url: str,
    http_get=None,
    reintentos: int = 3,
    timeout: float = 10.0,
) -> list | dict:
    """Ejecuta la consulta HTTP con reintentos y backoff exponencial corto."""
    fetcher = http_get or _http_get_json
    ultimo_error: Exception | None = None
    for intento in range(reintentos):
        try:
            return fetcher(url, timeout=timeout)
        except urllib.error.HTTPError as exc:
            ultimo_error = exc
            if exc.code < 500 and exc.code != 429:
                raise ErrorClimaAPI(f"Error HTTP {exc.code} desde Open-Meteo: {exc.reason}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ErrorClimaAPI) as exc:
            ultimo_error = exc
            logger.warning("Intento %d/%d fallido en Open-Meteo: %s", intento + 1, reintentos, exc)
        if intento < reintentos - 1:
            time.sleep(0.5 * (2**intento))
    raise ErrorClimaAPI(f"Fallo al consultar Open-Meteo tras {reintentos} intentos: {ultimo_error}") from ultimo_error


def _tipo_dia(ts: pd.Timestamp) -> str:
    return "Fin de semana" if ts.day_of_week >= 5 else "Semana laboral"


def puntos_de_consulta(catalogo: pd.DataFrame, geometrias: list, paso: float = PASO_MALLA_GRADOS) -> list[tuple[float, float]]:
    """Centroides de las 14 zonas más una malla de puntos dentro de los polígonos."""
    puntos = [(float(r.latitude_center), float(r.longitude_center)) for r in catalogo.itertuples()]
    lon_min = min(g.bounds[0] for _, _, g in geometrias)
    lat_min = min(g.bounds[1] for _, _, g in geometrias)
    lon_max = max(g.bounds[2] for _, _, g in geometrias)
    lat_max = max(g.bounds[3] for _, _, g in geometrias)
    lon = lon_min
    while lon <= lon_max:
        lat = lat_min
        while lat <= lat_max:
            if asignar_zona(lat, lon, geometrias, distancia_max_km=0)[1] == "dentro":
                puntos.append((round(lat, 4), round(lon, 4)))
            lat += paso
        lon += paso
    return puntos


def obtener_pronostico_open_meteo(
    catalogo: pd.DataFrame | None = None,
    geometrias: list | None = None,
    http_get=None,
    forecast_days: int = 2,
    timeout: float = 10.0,
) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Pronóstico horario por zona desde Open-Meteo.

    1. Consulta centroides + malla de puntos en una sola petición.
    2. Open-Meteo responde con la celda de su grilla más cercana; esa coordenada DEVUELTA se
       asigna a una zona con los polígonos WKT (punto en polígono).
    3. La lluvia de la zona es el promedio de sus celdas. Si una zona no recibe ninguna celda,
       se usa la respuesta de su centroide.
    """
    catalogo = catalogo if catalogo is not None else cargar_centroides()
    geometrias = geometrias if geometrias is not None else cargar_geometrias()
    puntos = puntos_de_consulta(catalogo, geometrias)

    params = urllib.parse.urlencode({
        "latitude": ",".join(f"{lat:.4f}" for lat, _ in puntos),
        "longitude": ",".join(f"{lon:.4f}" for _, lon in puntos),
        "hourly": "precipitation",
        "timezone": "America/Monterrey",
        "forecast_days": str(forecast_days),
    })
    payload = consultar_open_meteo_con_reintentos(f"{OPEN_METEO_URL}?{params}", http_get=http_get, timeout=timeout)
    respuestas = payload if isinstance(payload, list) else [payload]
    if len(respuestas) != len(puntos):
        raise ErrorClimaAPI(f"Se esperaban {len(puntos)} series de Open-Meteo y llegaron {len(respuestas)}")

    filas: list[dict] = []
    celdas_vistas: set[tuple[float, float]] = set()
    for i, resp in enumerate(respuestas):
        celda = (float(resp.get("latitude", puntos[i][0])), float(resp.get("longitude", puntos[i][1])))
        zona_celda, _ = asignar_zona(celda[0], celda[1], geometrias)  # tolera 2 km por polígonos truncados
        es_centroide = i < len(catalogo)
        hourly = resp.get("hourly") or {}
        for t_str, mm in zip(hourly.get("time") or [], hourly.get("precipitation") or []):
            # Open-Meteo marca la lluvia acumulada en la hora PREVIA (https://open-meteo.com/en/docs):
            # el valor de las 16:00 es la lluvia de 15:00 a 16:00. Restamos 1 h para alinearlo con HOUR.
            ts = pd.Timestamp(t_str) - pd.Timedelta(hours=1)
            mm = float(0.0 if mm is None else mm)
            if es_centroide:
                filas.append({"zone": catalogo.iloc[i]["zone"], "timestamp": ts, "mm": mm, "tipo": "centroide", "celda": celda})
            if zona_celda is not None and celda not in celdas_vistas:
                filas.append({"zone": zona_celda, "timestamp": ts, "mm": mm, "tipo": "poligono", "celda": celda})
        if zona_celda is not None:
            celdas_vistas.add(celda)
    if not filas:
        raise ErrorClimaAPI("Open-Meteo no devolvió series horarias")

    crudo = pd.DataFrame(filas)
    por_poligono = crudo[crudo["tipo"] == "poligono"]
    zonas_sin_celda = set(catalogo["zone"]) - set(por_poligono["zone"])
    usar = pd.concat([por_poligono, crudo[(crudo["tipo"] == "centroide") & crudo["zone"].isin(zonas_sin_celda)]])
    df = (usar.groupby(["zone", "timestamp"])
              .agg(precipitation_mm=("mm", "mean"), puntos_api=("celda", "nunique"), metodo_mapeo=("tipo", "first"))
              .reset_index())
    df["precipitation_mm"] = df["precipitation_mm"].round(2)
    df["date"] = df["timestamp"].dt.strftime("%Y-%m-%d")
    df["hour"] = df["timestamp"].dt.hour.astype(int)
    df["day_type"] = df["timestamp"].map(_tipo_dia)
    df["fuente"] = "open-meteo"
    return df[COLUMNAS_PRONOSTICO], ahora_monterrey()


def obtener_pronostico_historico(
    momento_ref: str | pd.Timestamp,
    horas_adelante: int = 6,
    ruta_ops: Path = RUTA_OPS_HISTORICO,
    catalogo: pd.DataFrame | None = None,
    geometrias: list | None = None,
) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Extrae horas t+1..t+N desde el dataset histórico para backtesting reproducible."""
    catalogo = catalogo if catalogo is not None else cargar_centroides()
    geometrias = geometrias if geometrias is not None else cargar_geometrias()
    ref_ts = pd.Timestamp(momento_ref).floor("h")

    ops = pd.read_csv(ruta_ops)
    ops["timestamp"] = pd.to_datetime(ops["date"]) + pd.to_timedelta(ops["hour"], unit="h")
    ventana = ops[(ops["timestamp"] >= ref_ts) & (ops["timestamp"] <= ref_ts + pd.Timedelta(hours=horas_adelante))].copy()
    if ventana.empty:
        raise ValueError(f"No hay datos históricos posteriores a {ref_ts} en {ruta_ops}")

    coords = catalogo.set_index("zone")[["latitude_center", "longitude_center"]]
    metodos = {
        z: mapear_coordenada_a_zona(r.latitude_center, r.longitude_center, geometrias)[1]
        for z, r in coords.iterrows()
    }

    filas = [
        {
            "zone": row.zone,
            "timestamp": row.timestamp,
            "date": row.date,
            "hour": int(row.hour),
            "day_type": row.day_type,
            "precipitation_mm": float(row.precipitation_mm),
            "lat_consulta": float(coords.loc[row.zone, "latitude_center"]),
            "lon_consulta": float(coords.loc[row.zone, "longitude_center"]),
            "lat_api": float(coords.loc[row.zone, "latitude_center"]),
            "lon_api": float(coords.loc[row.zone, "longitude_center"]),
            "metodo_mapeo": metodos[row.zone],
            "distancia_grilla_km": 0.0,
            "fuente": "historico",
        }
        for row in ventana.itertuples()
    ]
    return pd.DataFrame(filas, columns=COLUMNAS_PRONOSTICO), ref_ts


ESCENARIOS_SIMULACION: dict[str, dict] = {
    "frente_sur": {
        "hora_ref": "2026-12-15 15:00",
        "descripcion": "Frente entrando por el sur (1–2h acción inmediata + 3h pre-alerta en San Pedro)",
        "lluvia": {
            "Santiago": {1: 5.4, 2: 7.2, 3: 6.1},
            "Carretera Nacional": {1: 3.1, 2: 5.8, 3: 5.0},
            "Santa Catarina": {1: 0.4, 2: 5.2, 3: 5.5},
            "MTY_Apodaca_Huinalá": {1: 0.0, 2: 0.2, 3: 2.6},
            "San Pedro": {1: 0.0, 2: 2.4, 3: 5.6},
            "Centro": {1: 0.0, 2: 0.3, 3: 5.4},
        },
    },
    "tormenta_pico": {
        "hora_ref": "2026-12-15 11:00",
        "descripcion": "Tormenta severa entrando al pico de almuerzo (12–13 h) en 8 zonas (activa anti-fatiga)",
        "lluvia": {
            "Santiago": {1: 7.5, 2: 8.2, 3: 5.0},
            "Carretera Nacional": {1: 6.8, 2: 7.4, 3: 4.5},
            "Santa Catarina": {1: 6.2, 2: 7.0, 3: 4.0},
            "MTY_Apodaca_Huinalá": {1: 5.5, 2: 6.4, 3: 3.5},
            "San Pedro": {1: 5.8, 2: 6.5, 3: 3.2},
            "Centro": {1: 5.2, 2: 6.1, 3: 3.0},
            "Mitras Centro": {1: 5.0, 2: 5.9, 3: 2.8},
            "San Nicolás": {1: 4.8, 2: 5.5, 3: 2.5},
        },
    },
    "pre_alerta_3h": {
        "hora_ref": "2026-12-15 10:00",
        "descripcion": "Lluvia intensa prevista solo en t+3 (13:00 h): pre-alerta preventiva sin gasto inmediato",
        "lluvia": {
            "Santiago": {1: 0.0, 2: 0.0, 3: 6.8},
            "Carretera Nacional": {1: 0.0, 2: 0.0, 3: 6.2},
            "Centro": {1: 0.0, 2: 0.0, 3: 5.5},
        },
    },
    "llovizna_falsa_alarma": {
        "hora_ref": "2026-12-15 12:00",
        "descripcion": "Llovizna marginal (0.2–0.4 mm/hr) en hora pico: filtrada sin falsos positivos",
        "lluvia": {
            "Santiago": {1: 0.4, 2: 0.3, 3: 0.2},
            "Carretera Nacional": {1: 0.3, 2: 0.4, 3: 0.2},
            "Centro": {1: 0.4, 2: 0.4, 3: 0.3},
            "San Pedro": {1: 0.2, 2: 0.3, 3: 0.2},
        },
    },
    "madrugada_3am": {
        "hora_ref": "2026-12-15 02:00",
        "descripcion": "Lluvia fuerte de madrugada (03–04 h): filtrada por bajo volumen (< 3 pedidos)",
        "lluvia": {
            "Santiago": {1: 6.5, 2: 6.5, 3: 4.0},
            "Centro": {1: 6.5, 2: 6.5, 3: 4.0},
            "San Nicolás": {1: 6.5, 2: 6.5, 3: 4.0},
        },
    },
}


def parsear_lluvia_personalizada(
    especificacion: str,
    zonas_validas: set[str] | None = None,
) -> dict[str, dict[int, float]]:
    """Función pura: convierte 'Zona=m1,m2,m3;Otra=m1' en {zona: {1: m1, 2: m2, 3: m3}}."""
    resultado: dict[str, dict[int, float]] = {}
    bloques = [b.strip() for b in especificacion.split(";") if b.strip()]
    if not bloques:
        raise ValueError("Especificación de lluvia vacía. Usa el formato 'Santiago=5.4,7.2,6.1;Centro=0,2.5,0'.")

    for bloque in bloques:
        if "=" not in bloque:
            raise ValueError(f"Formato inválido en '{bloque}'. Se esperaba 'Zona=m1,m2,m3'.")
        zona_raw, valores_raw = bloque.split("=", 1)
        zona = zona_raw.strip()
        if zonas_validas is not None and zona not in zonas_validas:
            raise ValueError(f"Zona desconocida en --lluvia: '{zona}'.")
        partes = [p.strip() for p in valores_raw.split(",") if p.strip()]
        if not 1 <= len(partes) <= 3:
            raise ValueError(f"La zona '{zona}' debe tener entre 1 y 3 valores horarios (t+1..t+3).")
        offsets: dict[int, float] = {}
        for idx, val_str in enumerate(partes, start=1):
            val = float(val_str)
            if val < 0:
                raise ValueError(f"Precipitación negativa en '{zona}': {val}")
            offsets[idx] = val
        resultado[zona] = offsets
    return resultado


def obtener_pronostico_demo(
    momento_ref: str | pd.Timestamp | None = None,
    catalogo: pd.DataFrame | None = None,
    geometrias: list | None = None,
    escenario: str = "frente_sur",
    lluvia_personalizada: dict[str, dict[int, float]] | str | None = None,
) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Genera escenarios de simulación operativa o lluvia personalizada en horizonte t+1..t+3."""
    if escenario not in ESCENARIOS_SIMULACION:
        disponibles = ", ".join(sorted(ESCENARIOS_SIMULACION))
        raise ValueError(f"Escenario '{escenario}' no reconocido. Opciones: {disponibles}")

    catalogo = catalogo if catalogo is not None else cargar_centroides()
    geometrias = geometrias if geometrias is not None else cargar_geometrias()
    config_esc = ESCENARIOS_SIMULACION[escenario]
    ref_raw = momento_ref if momento_ref is not None else config_esc["hora_ref"]
    ref_ts = pd.Timestamp(ref_raw).floor("h")

    zonas_validas = set(catalogo["zone"].astype(str))
    if isinstance(lluvia_personalizada, str):
        lluvia_mapa = parsear_lluvia_personalizada(lluvia_personalizada, zonas_validas=zonas_validas)
    elif lluvia_personalizada is not None:
        lluvia_mapa = lluvia_personalizada
    else:
        lluvia_mapa = config_esc["lluvia"]

    if lluvia_personalizada is not None:
        fuente = "simulacion:personalizada"
    elif escenario == "frente_sur":
        fuente = "demo"
    else:
        fuente = f"simulacion:{escenario}"

    filas: list[dict] = []
    for row in catalogo.itertuples():
        zona_wkt, metodo = mapear_coordenada_a_zona(row.latitude_center, row.longitude_center, geometrias)
        assert zona_wkt is not None
        for offset in (1, 2, 3):
            ts = ref_ts + pd.Timedelta(hours=offset)
            mm = float(lluvia_mapa.get(zona_wkt, {}).get(offset, 0.0))
            filas.append({
                "zone": zona_wkt,
                "timestamp": ts,
                "date": ts.strftime("%Y-%m-%d"),
                "hour": int(ts.hour),
                "day_type": _tipo_dia(ts),
                "precipitation_mm": mm,
                "lat_consulta": float(row.latitude_center),
                "lon_consulta": float(row.longitude_center),
                "lat_api": float(row.latitude_center),
                "lon_api": float(row.longitude_center),
                "metodo_mapeo": metodo,
                "distancia_grilla_km": 0.0,
                "fuente": fuente,
            })

    return pd.DataFrame(filas, columns=COLUMNAS_PRONOSTICO), ref_ts
