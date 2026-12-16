"""Backtest del motor: deja un evento de lluvia fuera, ajusta con el resto y predice el evento omitido.

Mide qué tan bien el modelo del motor proyecta el ratio real en horas con lluvia que no vio.
Limitaciones (declaradas también en justificacion_umbrales.md):
- Usa la lluvia OBSERVADA, no un pronóstico: no mide el error del pronóstico de Open-Meteo.
- Las 3 tormentas con bono participan en el cálculo de k; su validación no es independiente.

Uso, desde repository/:
    python modulo2_motor_alertas/backtest.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_DIR = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO_DIR / "modulo1_diagnostico" / "src"), str(Path(__file__).resolve().parent / "src")]

import metricas as m  # noqa: E402
import reglas  # noqa: E402

RUTA_OPS = REPO_DIR / "modulo1_diagnostico" / "data" / "processed" / "operations_hourly_enriched.csv"


def cargar_horas_con_lluvia() -> pd.DataFrame:
    """Horas-zona con lluvia, con su base comparable, tramo y si su evento tuvo bono (prima media >= 5 MXN)."""
    ops = (pd.read_csv(RUTA_OPS).pipe(m.agregar_metricas).pipe(m.agregar_base_comparable)
           .pipe(m.identificar_eventos_lluvia))
    prima_evento = ops.dropna(subset=["evento_id"]).groupby("evento_id")["prima_unitaria"].mean()
    ops["evento_con_bono"] = ops["evento_id"].isin(prima_evento.index[prima_evento >= reglas.PRIMA_MIN_MXN])
    ops["tramo"] = ops["rain_bin"].astype(str)
    return ops[ops["hay_lluvia"]].copy()   # >= 0.5 mm/h, igual que las tablas del notebook 02


def ajustar(df: pd.DataFrame) -> dict:
    """Parámetros del motor estimados en horas de lluvia sin bono."""
    return {"zona": df.groupby("zone")["d_rt"].mean(), "tramo": df.groupby("tramo")["d_rt"].mean(),
            "media": df["d_rt"].mean(), "pedidos": df.groupby("tramo")["d_pedidos"].mean()}


def proyectar(df: pd.DataFrame, p: dict, k: float, extra: pd.Series | float = 0.0) -> pd.Series:
    """Mismo modelo que reglas.proyectar_hora, vectorizado."""
    d_rt = (1 + df["zone"].map(p["zona"])) * (1 + df["tramo"].map(p["tramo"]).fillna(p["media"])) / (1 + p["media"]) - 1
    pedidos = df["pedidos_base"] * (1 + df["tramo"].map(p["pedidos"]).fillna(p["pedidos"].mean()))
    return pedidos / (df["rt_base"] * (1 + d_rt + k * extra))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    lluvia = cargar_horas_con_lluvia()
    k = reglas.cargar_referencias().k
    limpia = lluvia[~lluvia["evento_con_bono"]]

    partes = []
    for evento in limpia["evento_id"].dropna().unique():
        prueba = limpia[limpia["evento_id"] == evento].copy()
        prueba["proyectado"] = proyectar(prueba, ajustar(limpia[limpia["evento_id"] != evento]), k)
        partes.append(prueba)
    bt = pd.concat(partes)

    error = bt["proyectado"] - bt["ratio"]
    alerta, saturada = bt["proyectado"] >= m.UMBRAL_SATURACION, bt["ratio"] > m.UMBRAL_SATURACION
    print(f"Eventos sin bono: {bt['evento_id'].nunique()} | horas-zona evaluadas: {len(bt)}")
    print(f"Error absoluto medio del ratio: {error.abs().mean():.2f}")
    print(f"Sesgo (proyectado − real): pico {error[bt['pico']].mean():+.2f} | valle {error[~bt['pico']].mean():+.2f}")
    print(f"Proyección >= 1.8 frente a saturación real: precisión {(alerta & saturada).sum() / alerta.sum():.2f}, "
          f"detección {(alerta & saturada).sum() / saturada.sum():.2f}")

    # Referencias para saber cuánto aporta el modelo (revisión crítica C1 y C2).
    trivial = bt["pico"]  # "alertar si llueve en hora pico"
    ingenuo = bt["pedidos_base"] * (1 + limpia["d_pedidos"].mean()) / (bt["rt_base"] * (1 + limpia["d_rt"].mean()))
    print("\nFrente a referencias simples (saturación real > 1.8):")
    for nombre, marca, mae in (("Modelo del motor (>= 1.8)", alerta, error.abs().mean()),
                               ("Regla trivial: llueve en pico", trivial, float("nan")),
                               ("Modelo ingenuo sin zona ni tramo", ingenuo >= m.UMBRAL_SATURACION,
                                (ingenuo - bt["ratio"]).abs().mean())):
        print(f"  {nombre:<34} alertas {int(marca.sum()):3d} | precisión {(marca & saturada).sum() / marca.sum():.2f} | "
              f"detección {(marca & saturada).sum() / saturada.sum():.2f} | error medio "
              + ("—" if pd.isna(mae) else f"{mae:.3f}"))
    fuera = saturada & ~bt["pico"]
    nivel = bt["zone"].map(reglas.cargar_referencias().sensibilidad["nivel_sensibilidad"])
    alerta_motor = pd.Series([  # la regla completa del motor: umbral de lluvia por zona y franja + riesgo >= MEDIO
        r.precipitation_mm >= reglas.umbral_lluvia_zona(n, r.hour)
        and r.pedidos_base >= reglas.MIN_PEDIDOS_ALERTA
        and reglas.clasificar_riesgo(r.proyectado, n, r.precipitation_mm) != "BAJO"
        for r, n in zip(bt.itertuples(), nivel)], index=bt.index)
    print(f"  Regla completa del motor (alerta)  alertas {int(alerta_motor.sum()):3d} | precisión "
          f"{(alerta_motor & saturada).sum() / alerta_motor.sum():.2f} | detección {(alerta_motor & saturada).sum() / saturada.sum():.2f}")
    print(f"  Saturaciones fuera de pico: {int(fuera.sum())} ({', '.join(sorted(bt.loc[fuera, 'zone'].unique()))}); "
          f"el motor anticipa {int((fuera & alerta_motor).sum())}, la regla trivial 0.")

    print("\nError por evento (con 8 eventos, cada uno pesa):")
    inicio = pd.to_datetime(bt["date"]) + pd.to_timedelta(bt["hour"], unit="h")
    por_evento = bt.assign(err=error, inicio=inicio).groupby("evento_id").agg(
        inicio=("inicio", "min"), horas_zona=("err", "size"),
        error_medio=("err", lambda e: e.abs().mean()), sesgo=("err", "mean"))
    for ev in por_evento.sort_values("inicio").itertuples():
        print(f"  {pd.Timestamp(ev.inicio):%d-%b %H:%M}  n={ev.horas_zona:3d}  error {ev.error_medio:.2f}  sesgo {ev.sesgo:+.2f}")

    print("\nUmbral de alerta (con >= 3 pedidos base):")
    for corte in (1.2, 1.35, 1.5, 1.8):
        a = (bt["proyectado"] >= corte) & (bt["pedidos_base"] >= reglas.MIN_PEDIDOS_ALERTA)
        print(f"  {corte:.2f}: {a.sum():3d} alertas | detecta {(a & saturada).sum() / saturada.sum():.0%} de las saturaciones "
              f"| {(a & (bt['ratio'] > m.SALUDABLE_MAX)).sum() / a.sum():.0%} con ratio real > 1.2")

    con_bono = lluvia[lluvia["evento_con_bono"]]
    err_bono = proyectar(con_bono, ajustar(limpia), k, con_bono["extra"]) - con_bono["ratio"]
    print(f"\nTormentas con bono (no independiente: participan en k): error medio {err_bono.abs().mean():.2f}, "
          f"sesgo {err_bono.mean():+.2f}")

    critica = bt[(bt["zone"].map(reglas.cargar_referencias().sensibilidad["nivel_sensibilidad"]) == "Crítica")
                 & ~bt["pico"] & (bt["precipitation_mm"] >= reglas.LLUVIA_ZONA_CRITICA_MM)]
    print(f"Valle, zona Crítica, >= 2 mm/h: {len(critica)} horas-zona, proyectado {critica['proyectado'].mean():.2f}, "
          f"real {critica['ratio'].mean():.2f}, saturadas {int((critica['ratio'] > m.UMBRAL_SATURACION).sum())}")
    print(f"Pendiente k = {k:.4f}: cada MXN extra suma {k:.2%} de la flota base de la zona; sin bono, extra = 0.")
    print(f"Horas-zona del backtest con correlación proyectado/real: r = {np.corrcoef(bt['proyectado'], bt['ratio'])[0, 1]:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
