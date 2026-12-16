"""Rutas del simulador y acceso al código entregado de los Módulos 1, 2 y 3 (sin copiarlo)."""

from __future__ import annotations

import sys
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parent
REPO_DIR = DEMO_DIR.parent
MODULO1_DIR = REPO_DIR / "modulo1_diagnostico"
DATOS_SIMULADOS = DEMO_DIR / "datos_simulados"

for _ruta in (
    DEMO_DIR,
    MODULO1_DIR / "src",
    REPO_DIR / "modulo2_motor_alertas",
    REPO_DIR / "modulo2_motor_alertas" / "src",
    REPO_DIR / "modulo3_agente_telegram",
    REPO_DIR / "modulo3_agente_telegram" / "src",
):
    if str(_ruta) not in sys.path:
        sys.path.insert(0, str(_ruta))
