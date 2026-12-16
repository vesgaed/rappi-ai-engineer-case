# Justificación de umbrales y reglas del motor (Módulo 2)

**Insumos:** tablas de `modulo1_diagnostico/data/insights/` y 14 polígonos de zona. **Objetivo:** ratio proyectado ≤ 1.2.
**Validación:** `python modulo2_motor_alertas/backtest.py` (deja un evento de lluvia fuera y lo predice).

## 2a · API de clima y mapeo a zonas

**Open-Meteo** (`api.open-meteo.com/v1/forecast`): precipitación horaria en mm, igual que el dataset; las 14 zonas en una sola petición; sin API key. WeatherAPI y OpenWeatherMap piden key, y el plan gratuito de OpenWeatherMap entrega bloques de 3 h.

- Cada centroide se valida contra su polígono (`shapely`, *point-in-polygon*); Santiago y Carretera Nacional usan respaldo por cercanía ≤ 2 km porque su polígono viene recortado.
- **Hora:** Open-Meteo marca a las 16:00 la lluvia de 15:00–16:00. El motor resta 1 h para alinearlo con `HOUR` del dataset (prueba `test_open_meteo_se_corre_una_hora`).
- Límite: el plan gratuito es para uso no comercial; en producción Rappi necesitaría la licencia comercial.

## 2b.1 · ¿Qué lluvia dispara la alerta? No es igual en todas las zonas

Evidencia: 322 horas-zona con lluvia ≥ 0.5 mm/h en los 8 eventos **sin bono** de marzo.

| Franja y sensibilidad (P3) | Evidencia | Regla |
|---|---|---|
| Pico (12–14, 19–21 h), todas | 96 % saturadas; desde 0.5 mm/h ya se satura el 93–100 % | ≥ 0.5 mm/h |
| Valle, Crítica (Santiago, Carretera Nacional) | 1 de 10 saturadas con 0.5–2; **12 de 16** con ≥ 2 | ≥ 0.5 mm/h; con ≥ 2 mm/h, nivel mínimo ALTO |
| Valle, Alta (Santa Catarina, Apodaca-Huinalá) | 0 de 26 saturadas; ratio ~1.4 con ≥ 2 | ≥ 2 mm/h |
| Valle, Normal (10 zonas) | **0 de 130** saturadas; ratio ~1.3 con ≥ 2 | ≥ 5 mm/h (evita pagar de más, P4) |

Además: pedidos proyectados ≥ 3 (de madrugada un ratio alto con 1–2 pedidos es ruido, P1) y ratio proyectado ≥ **1.35**. Niveles: MEDIO ≥ 1.35, ALTO ≥ 1.8, CRÍTICO ≥ 2.4.
**Por qué 1.35:** en el backtest detecta el 97 % de las horas que se saturaron (161 alertas) y el 99 % de sus alertas tuvo ratio real > 1.2. Con 1.2 sube a 208 alertas y el 7 % son falsas.

## 2b.2 · ¿Con cuánta anticipación actuar?

**Dos etapas.** La hora en curso y las 2 siguientes son **acción inmediata** (subir el pago en los próximos 30 min). La hora 3 es **pre-alerta**: mantener la tarifa y confirmar en 60 min.

- La flota responde al pago **en la misma hora** y no arrastra efecto a la siguiente (P5: coeficiente de la hora anterior −0.010). Pagar 3 h antes es gasto sin efecto, como los 36,111 MXN pagados en seco en P4.
- Tampoco hay deterioro antes de que empiece a llover (P2), así que esperar a t−2 no pierde capacidad de reacción.

## 2b.3 · ¿Cuánto subir? De X a Y MXN

```
Δrt          = (1 + Δrt_zona) · (1 + Δrt_tramo) / (1 + Δrt_media) − 1     cambio de flota con lluvia, sin bono
ratio_proy   = pedidos_base · (1 + Δped_tramo) / (repartidores_base · (1 + Δrt))
X            = tarifa base de la zona y hora (sin recargo de pico)
Y            = tarifa_base + (ratio_proy·(1+Δrt) / 1.2 − 1 − Δrt) / k       pago que deja el ratio en 1.2
Y final      = entre X + 5 y 97 MXN
```

- **Base comparable:** horas secas pagadas a tarifa base (≤ 62 MXN). Con recargo de pico ninguna hora seca se saturó, así que compararse contra ellas exageraba el efecto de la lluvia.
- **k = 0.0278:** cada MXN sobre la tarifa base suma 2.8 % de repartidores bajo lluvia (r = 0.92; intervalo de 90 % por evento: 0.024–0.030).
- **Tope de 97 MXN:** es el máximo pagado en el histórico; más allá no hay evidencia. Si Y lo toca, la alerta lo dice y da el ratio que queda (en `tormenta_pico`, Santiago 56 → 97 deja el ratio en ~1.3).
- Ejemplos: Santiago, martes 16:00 con 7.2 mm/h → ratio 1.59, **55 → 61 MXN**. Santiago, 13:00 con 8.2 mm/h → ratio 3.95, **56 → 97 MXN** (el cálculo da 101).

**Backtest, dejando un evento fuera (322 horas-zona):** error absoluto medio del ratio 0.39; sesgo +0.03 en pico y −0.09 en valle; con la proyección ≥ 1.8, precisión 0.96 y detección 0.91. El modelo anterior, con base que mezclaba tarifas, tenía error 0.43 y subestimaba el pico en −0.29.
**Límites:** usa lluvia observada, no pronosticada, así que no mide el error del pronóstico. Las 3 tormentas con bono (error 0.12) participan en el cálculo de k, así que no son una validación independiente. En valle, zona Crítica con ≥ 2 mm/h, el modelo proyecta 1.48 y lo real fue 2.13; por eso esa regla sube el nivel a ALTO.

## 2b.4 · ¿Cómo no repetir la alerta del mismo evento?

Estado por zona en `data/estado_alertas.json` con ventana de **3 h**: las 11 lluvias de marzo duraron de 2 a 5 h. Dentro de la ventana solo se vuelve a avisar si hay **escalamiento**: sube el nivel, una pre-alerta pasa a acción inmediata, o Y sube ≥ 8 MXN. Cada decisión queda en `logs/motor_alertas.jsonl`.

## 2c · Salida (`python modulo2_motor_alertas/motor.py --escenario frente_sur`)

```
Zona: Santiago
Precipitación esperada: 7.2 mm/hr en las próximas 2 horas
Riesgo: ALTO (ratio proyectado ~1.7 basado en histórico)
Acción recomendada: subir earnings de 53 a 62 MXN en los próximos 30 min
Zonas secundarias a monitorear: Carretera Nacional, Santa Catarina
```
