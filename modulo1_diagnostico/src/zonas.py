"""Asignación de coordenadas (lat, lon) a la zona operacional correcta.

Se usa en el ETL (validación), en los tests y en el Módulo 2 (forecast -> zona).

Regla:
  1. Si el punto cae dentro de uno o más polígonos -> la zona con menor zone_id
     (desempate determinista para los solapes mínimos de 0.01-0.04 km² entre zonas vecinas).
  2. Si no cae en ninguno -> la zona más cercana, siempre que esté a menos de
     DISTANCIA_MAX_KM. Necesario porque los polígonos de Santiago y Carretera Nacional
     vienen truncados en la fuente y su reconstrucción es aproximada.
  3. Si está más lejos -> None (el punto está fuera del área de operación).
"""

from pathlib import Path

import pandas as pd
from shapely import wkt
from shapely.geometry import Point

KM_POR_GRADO = 105.0        # aproximación promedio lat/lon a ~25.7° N, suficiente para distancias cortas
DISTANCIA_MAX_KM = 2.0

RUTA_POLIGONOS = Path(__file__).resolve().parents[1] / "data" / "processed" / "zone_polygons_clean.csv"


def cargar_geometrias(ruta=RUTA_POLIGONOS):
    """Devuelve una lista [(zone_id, zone, geometria)] ordenada por zone_id."""
    tabla = pd.read_csv(ruta).sort_values("zone_id")
    return [(int(f.zone_id), f.zone, wkt.loads(f.geometry_wkt)) for f in tabla.itertuples()]


def asignar_zona(lat, lon, geometrias, distancia_max_km=DISTANCIA_MAX_KM):
    """Devuelve (zona, metodo) con metodo en {'dentro', 'cercana'}, o (None, 'fuera')."""
    punto = Point(lon, lat)  # WKT usa (longitud, latitud)

    for _, zona, geometria in geometrias:
        if geometria.contains(punto):
            return zona, "dentro"

    zona, distancia_km = min(
        ((zona, geometria.distance(punto) * KM_POR_GRADO) for _, zona, geometria in geometrias),
        key=lambda par: par[1],
    )
    if distancia_km <= distancia_max_km:
        return zona, "cercana"
    return None, "fuera"
