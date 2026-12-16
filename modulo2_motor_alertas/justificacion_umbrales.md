# Justificación de Umbrales y Reglas del Motor (Módulo 2)

**Rappi · Motor de Alertas Tempranas · Monterrey**

- **Insumos:** 4 tablas puente de `modulo1_diagnostico/data/insights/` · 14 polígonos WKT (`EPSG:4326`)
- **Horizonte móvil:** 1–3 h · **Objetivo de calibración:** Ratio = `1.20`

---

## Indicadores clave de diseño

| Regla / Parámetro | Justificación cuantitativa (Módulo 1) |
|---|---|
| **`≥ 0.5 mm/hr` (umbral base)** | Activa el efecto tijera (`+13%` a `+27%` pedidos, `-20%` a `-37%` RT); modulado a `0.5 / 2.0 / 5.0 mm/hr` fuera de pico según sensibilidad. |
| **`1–2 h` acción \| `3 h` pre-alerta** | La flota responde en la misma hora (`t = +0.328`) sin memoria (`t-1 = -0.010`): evita quemar presupuesto en seco y filtra falsos positivos. |
| **`+2.834%` RT por `+1 MXN`** | Elasticidad histórica bajo lluvia (`r = 0.88`) para calcular `"de X a Y MXN"` exactos hacia Ratio = `1.20`, con *cooldown* de `3 h`. |

---

## 2a · ¿Por qué Open-Meteo y cómo se mapean las 14 zonas WKT?

**Respuesta directa:** Se eligió **Open-Meteo (`api.open-meteo.com/v1/forecast`)** porque entrega precipitación de **1 en 1 hora (`mm/hr`)** idéntica a `RAW_DATA`, soporta consulta *batch* de las **14 zonas en 1 sola petición** (`timezone=America/Monterrey`) y no exige API key ni tarjeta.

- **Comparativa y mapeo WKT (`src/clima.py` + `zonas.py`):** WeatherAPI no ofrece *batch* gratuito y OpenWeatherMap sin tarjeta solo entrega bloques de 3 h (`/2.5/forecast`). `zonas.asignar_zona` valida cada centroide con *point-in-polygon* (`shapely` sobre `zone_polygons_clean.csv`, con respaldo `≤ 2 km` en *Santiago* y *Carretera Nacional*), audita la distancia a la celda meteorológica (~`0.1°`) y reintenta 3 veces con *backoff* ante errores HTTP.

---

## 2b.1 · ¿Qué umbral de lluvia (`mm/hr`) dispara alerta? ¿Es igual en todas las zonas?

**Respuesta directa:** **No es igual para todas las zonas ni para todas las horas.** Debajo de `0.5 mm/hr` no se alerta (llovizna marginal, ratio promedio `0.89`). En **hora pico (`12–14 h`, `19–21 h`)** el umbral es **`≥ 0.5 mm/hr` en las 14 zonas**; **fuera de pico** se diferencia según sensibilidad:

| Sensibilidad (P3) | Zonas | Umbral en pico | Umbral fuera de pico | Evidencia histórica (Módulo 1) |
|---|---|---|---|---|
| **Crítica** | *Santiago, Carretera Nacional* | `≥ 0.5 mm/hr` | **`≥ 0.5 mm/hr`** | Incluso con `0.5–2 mm/hr` promedian ratios `2.22` y `2.03` (`-46%` y `-39%` RT). |
| **Alta** | *Santa Catarina, MTY_Apodaca_Huinalá* | `≥ 0.5 mm/hr` | **`≥ 2.0 mm/hr`** | Deterioro intermedio (`Δ ratio +0.91` y `+0.84`; `43%`–`39%` saturadas). |
| **Normal** | 10 zonas urbanas restantes | `≥ 0.5 mm/hr` | **`≥ 5.0 mm/hr`** | Fuera de pico solo saturan bajo lluvia fuerte (`≥ 5 mm/hr`); evita sobre-pago (P4). |

- **Filtros anti-ruido:** En pico sin bono la lluvia satura el **96%** de horas-zona (ratio `2.65` vs. `7%` fuera de pico). El motor exige además `pedidos_proyectados ≥ 3.0` (evita la trampa de las `3 AM` de P1) y `ratio_proyectado ≥ 1.35` (`MEDIO ≥ 1.35`, `ALTO ≥ 1.80`, `CRÍTICO ≥ 2.40` o `≥ 2.10` en pico con `≥ 15` pedidos).

---

## 2b.2 · ¿Con cuánta anticipación actuar? (`forecast 1h vs 3h`: precisión vs. reacción)

**Respuesta directa:** **Esquema en dos etapas: a `1–2 horas` (`ACCION_INMEDIATA`) se recomienda subir earnings en los próximos 30 min; a `3 horas` (`PRE_ALERTA_MONITOREO`) se emite aviso preventivo manteniendo la tarifa actual `X`.**

- **Trade-off precisión vs. reacción (P2 y P5):** En P2 no existe deterioro previo a la lluvia (`Δ ratio(t-1) = -0.02`) y en P5 la oferta actúa sin memoria entre horas (`earnings(t) = +0.328` vs. `t-1 = -0.010`; al apagar un bono el exceso de flota cae de `+74%` a `-4%` en 1 h). Subir pagos 3 h antes repite el gasto ineficiente en seco detectado en P4 y cuesta dinero ante falsos positivos meteorológicos.

---

## 2b.3 · ¿Cuánto debe subir el earnings recomendado? (`"de X a Y MXN"` específico)

**Respuesta directa:** Monto exacto por `(zona, hora, tipo_día)`: `X = round(earnings_ref)` y `Y = round(X + clip((ΔRT_nec − ΔRT_bin) / 0.02834, 5, 40))`, calculado para devolver el ratio proyectado al techo saludable de **`1.20`**.

- **Fórmula histórica (`src/reglas.py`):**
  1. `X` sale de `base_operativa_zona_hora.csv` (evita montos fijos entre bloques horarios como el 12 y 15 de marzo en P4).
  2. Sin bono, el ratio proyectado es `ratio_proy = ratio_base · (1 + Δped_bin) / (1 + ΔRT_bin)` desde `efecto_lluvia_zona_bin.csv`.
  3. La brecha de flota para cerrar en `1.20` es `ΔRT_nec = ratio_base · (1 + Δped_bin) / 1.20 − 1`, dividida entre la pendiente bajo lluvia **`+2.834% RT/MXN`** (`r = 0.88`, IC 90% `[2.72%, 2.96%]`, `respuesta_earnings.csv`).
  - *Ejemplo Santiago (`5–8 mm/hr`):* **`54 → 66 MXN`** en valle (`15:00`) y **`63 → 98 MXN`** entrando a pico (`12:00`).

---

## 2b.4 · ¿Cómo se evita mandar la misma alerta dos veces por el mismo evento?

**Respuesta directa:** Estado persistente por zona (`data/estado_alertas.json`) con **ventana configurable de `3 horas` (*cooldown*)** que bloquea duplicados y **solo re-emite ante escalamiento material (`[ESCALAMIENTO]`)**.

- **Regla de escalamiento (`src/deduplicacion.py`):** Las 11 lluvias de marzo duraron `2–5 h` (~`3 h` media). Dentro de `3 h` solo se re-alerta si: **(1)** sube el nivel de riesgo (`MEDIO → ALTO → CRÍTICO`), **(2)** pasa de `PRE_ALERTA_MONITOREO` (`3 h`) a `ACCION_INMEDIATA` (`1–2 h`), o **(3)** el pago requerido `Y` sube **`≥ +8 MXN`** (cruce valle → pico). Cada decisión queda auditada en `logs/motor_alertas.jsonl`.

---

## Trazabilidad directa con el output `2c` (`motor.py`) y entregables

- `Zona: Santiago` → centroide validado contra polígonos WKT (`zonas.py`).
- `Precipitación esperada: 7.2 mm/hr en las próximas 2 horas` → pico horario Open-Meteo (`t+1..t+2`).
- `Riesgo: ALTO (ratio proyectado ~2.2 basado en histórico)` → proyección de `efecto_lluvia_zona_bin.csv`.
- `Acción recomendada: subir earnings de 54 a 66 MXN en los próximos 30 min` → fórmula `X→Y` + regla `1–2 h`.
- `Zonas secundarias a monitorear: Carretera Nacional, Santa Catarina` → vecinas WKT (`neighbor_zones`) ordenadas por ratio y `d_ratio`.

**Entregables (`modulo2_motor_alertas/`):** `src/clima.py`, `src/reglas.py`, `src/deduplicacion.py`, `motor.py` (con salida `--json` para `modulo3_agente_telegram/agente.py`), `justificacion_umbrales.pdf` y `justificacion_umbrales.md`.
