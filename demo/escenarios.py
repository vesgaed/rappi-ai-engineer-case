"""Escenarios precargados del simulador. La lluvia se da por zona y por hora desde el inicio (+1, +2…).

Las tres primeras horas de `frente_sur` y `tormenta_pico` son las mismas del Módulo 2.
"""

from __future__ import annotations

import _rutas  # noqa: F401
from clima import ESCENARIOS_SIMULACION


def _extender(base: dict, extra: dict[str, dict[int, float]]) -> dict[str, dict[int, float]]:
    lluvia = {z: dict(h) for z, h in base.items()}
    for zona, horas in extra.items():
        lluvia.setdefault(zona, {}).update(horas)
    return lluvia


ESCENARIOS_DEMO: dict[str, dict] = {
    "tormenta_pico": {
        "titulo": "Tormenta en el pico de almuerzo",
        "descripcion": "Una tormenta fuerte entra a las 12:00 en 8 zonas; se va hacia las 15:00.",
        "inicio": ESCENARIOS_SIMULACION["tormenta_pico"]["hora_ref"],
        "horas": 7,
        "lluvia": _extender(ESCENARIOS_SIMULACION["tormenta_pico"]["lluvia"],
                            {"Santiago": {4: 2.4}, "Carretera Nacional": {4: 1.6}, "Santa Catarina": {4: 0.8}}),
    },
    "frente_sur": {
        "titulo": "Frente que entra por el sur",
        "descripcion": "Llueve primero en Santiago y avanza hacia el centro durante la tarde y la cena.",
        "inicio": ESCENARIOS_SIMULACION["frente_sur"]["hora_ref"],
        "horas": 8,
        "lluvia": _extender(ESCENARIOS_SIMULACION["frente_sur"]["lluvia"], {
            "Santiago": {4: 3.0},
            "Centro": {4: 6.0, 5: 4.2},
            "San Pedro": {4: 4.4, 5: 2.2},
            "Mitras Centro": {4: 3.8, 5: 3.0},
            "San Nicolás": {5: 2.8},
        }),
    },
    "pronostico_se_cae": {
        "titulo": "Pronóstico que se cae",
        "descripcion": "A las 17:00 se anuncia lluvia fuerte para la cena, pero no llega: la pre-alerta no gasta.",
        "inicio": "2026-12-15 17:00",
        "horas": 6,
        "lluvia": {"Santiago": {3: 6.5, 4: 6.0}, "Centro": {3: 5.8, 4: 5.0}, "San Pedro": {3: 5.5}},
        "confiabilidad": 0.0,
    },
    "lluvia_larga": {
        "titulo": "Lluvia larga en el sur",
        "descripcion": "Llueve 7 horas seguidas en Santiago y Carretera Nacional: una alerta por evento, no una por hora.",
        "inicio": "2026-12-15 11:00",
        "horas": 9,
        "lluvia": {
            "Santiago": {h: mm for h, mm in zip(range(1, 8), (3.5, 5.2, 6.0, 4.8, 3.6, 4.2, 2.6))},
            "Carretera Nacional": {h: mm for h, mm in zip(range(1, 8), (2.8, 4.6, 5.4, 4.0, 3.1, 3.8, 2.2))},
        },
    },
    "libre": {
        "titulo": "Ciudad seca (inyecta tú la lluvia)",
        "descripcion": "No llueve: usa \"Inyectar lluvia\" para crear la tormenta que quieras.",
        "inicio": "2026-12-15 11:00",
        "horas": 10,
        "lluvia": {},
    },
}
