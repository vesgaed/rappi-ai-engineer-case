"""Construye herramienta_analisis.html: un solo archivo, sin internet, con los datos del caso embebidos.

Uso:
    python demo/herramienta_analisis/construir.py   (desde repository/)

Lee los datos ya procesados del repositorio (Módulo 1) y usa las mismas funciones de
modulo1_diagnostico/src/metricas.py, así que cada cifra de la herramienta coincide con el notebook.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from shapely import wkt

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[1]
MOD1 = REPO / "modulo1_diagnostico"
sys.path.insert(0, str(MOD1 / "src"))
import metricas as m  # noqa: E402

# ------------------------------------------------------------------ Datos por hora y zona
ops = (
    pd.read_csv(MOD1 / "data/processed/operations_hourly_enriched.csv")
    .pipe(m.agregar_metricas)
    .pipe(m.agregar_base_comparable)
    .pipe(m.identificar_eventos_lluvia)
)
prima_evento = ops.dropna(subset=["evento_id"]).groupby("evento_id")["prima_unitaria"].mean()
eventos_bono = set(prima_evento.index[prima_evento >= 5])
ops["evento_id"] = ops["evento_id"].fillna(0).astype(int)
ops["bono"] = ops["evento_id"].isin(eventos_bono)

zonas_cat = pd.read_csv(MOD1 / "data/processed/zones_catalog_enriched.csv")
zonas = sorted(ops["zone"].unique())
fechas = sorted(ops["date"].unique())
iz = {z: i for i, z in enumerate(zonas)}
idt = {d: i for i, d in enumerate(fechas)}

columnas = {
    "z": ops["zone"].map(iz).tolist(),
    "d": ops["date"].map(idt).tolist(),
    "h": ops["hour"].tolist(),
    "o": ops["orders"].tolist(),
    "r": ops["connected_rt"].tolist(),
    "e": ops["earnings"].round(2).tolist(),
    "p": ops["precipitation_mm"].round(2).tolist(),
    "ev": ops["evento_id"].tolist(),
    "bono": ops["bono"].astype(int).tolist(),
    "pb": ops["pedidos_base"].round(3).tolist(),
    "rb": ops["rt_base"].round(3).tolist(),
    "tb": ops["tarifa_base"].round(2).tolist(),
}
dias = (
    ops.groupby("date")[["day_name_es", "day_type", "quincena"]].first().reindex(fechas)
    .reset_index().to_dict(orient="records")
)

# ------------------------------------------------------------------ Polígonos simplificados para el mapa
poligonos = pd.read_csv(MOD1 / "data/processed/zone_polygons_clean.csv")
col_wkt = next(c for c in poligonos.columns if "wkt" in c.lower() or "polygon" in c.lower() or "geometry" in c.lower())
formas = {}
for _, fila in poligonos.iterrows():
    geom = wkt.loads(fila[col_wkt]).simplify(0.0015, preserve_topology=True)
    partes = getattr(geom, "geoms", [geom])
    formas[fila["zone"]] = [[[round(x, 4), round(y, 4)] for x, y in p.exterior.coords] for p in partes]

catalogo = []
for _, f in zonas_cat.set_index("zone").reindex(zonas).reset_index().iterrows():
    catalogo.append({
        "zone": f["zone"], "lat": f["latitude_center"], "lon": f["longitude_center"], "area": f["area_km2"],
        "perfil": f["urban_profile"], "terreno": f["terrain_profile"], "vial": f["road_access_type"],
        "vecinas": f["neighbor_zones"], "descripcion": f["description"], "poligono": formas.get(f["zone"], []),
    })

# ------------------------------------------------------------------ Modelo del motor (mismo que el Módulo 2)
lluvia = ops[ops["hay_lluvia"]]
limpia = lluvia[~lluvia["bono"]]
k, intercepto = np.polyfit(lluvia["extra"], lluvia["d_rt"], 1)
modelo = {
    "k": round(float(k), 5),
    "intercepto": round(float(intercepto), 4),
    "d_rt_zona": limpia.groupby("zone")["d_rt"].mean().round(4).to_dict(),
    "d_rt_bin": limpia.groupby("rain_bin", observed=True)["d_rt"].mean().round(4).to_dict(),
    "d_rt_media": round(float(limpia["d_rt"].mean()), 4),
    "d_ped_bin": limpia.groupby("rain_bin", observed=True)["d_pedidos"].mean().round(4).to_dict(),
    "earnings_max": float(ops["earnings"].max()),
}
datos = {
    "zonas": zonas, "fechas": fechas, "dias": dias, "catalogo": catalogo, "filas": columnas,
    "modelo": modelo, "eventos_bono": sorted(int(e) for e in eventos_bono),
}

plantilla = (AQUI / "plantilla.html").read_text(encoding="utf-8")
plantilla = plantilla.replace("__TEXTOS__", (AQUI / "textos.js").read_text(encoding="utf-8"))
html = plantilla.replace("/*__DATOS__*/null", json.dumps(datos, ensure_ascii=False, separators=(",", ":")))
salida = AQUI / "herramienta_analisis.html"
salida.write_text(html, encoding="utf-8")
print(f"{salida} · {len(html) / 1024:,.0f} KB · {len(ops):,} filas · k={k:.4f}")
