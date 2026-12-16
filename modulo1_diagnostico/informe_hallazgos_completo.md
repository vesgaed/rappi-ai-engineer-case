# Módulo 1 — Informe Completo de Hallazgos, Gráficos y Metodología

**Rappi · Diagnóstico Operacional · Monterrey · Documento Técnico Completo**

- **Alcance:** 1–30 de marzo de 2024 · 14 zonas operacionales · 10,080 registros horarios · 95,158 pedidos (datos sintéticos)
- **Métrica central:** Ratio = Pedidos ÷ Repartidores (`< 0.5` sobre-oferta · `0.9–1.2` saludable · `> 1.8` saturación)

---

## 0. Estructura de Entregables, Métrica Central y Control de Variables Confusas

### Organización de carpetas (`modulo1_diagnostico/`)

- `01_proceso_etl.ipynb` y `src/etl.py`: limpian los 3 CSV crudos (`data/raw/`), auditan calidad y reparan polígonos WKT hacia `data/processed/`.
- `02_diagnostico_p1_p5.ipynb` y `src/metricas.py`: análisis reproducible de **P1–P5** con definiciones compartidas.
- `resumen_hallazgos.pdf` / `resumen_hallazgos.md` e `informe_hallazgos_completo.pdf` / `informe_hallazgos_completo.md`: síntesis de 1 página e informe extendido ilustrado (en formatos PDF y Markdown).
- `data/insights/` y `src/zonas.py`: 4 tablas puente y mapeo WKT consumidos por el Motor de Alertas (Módulo 2).

### Ratio promedio vs. Ratio agregado y rigor metodológico

- **Ratio agregado (`Σ Pedidos / Σ Repartidores`):** pondera cada fila por su flota conectada. Evita que una hora de madrugada (2/1 = 2.00) pese igual que una hora pico (50/50 = 1.00): el promedio simple da 1.50, mientras el agregado refleja la carga real (52/51 = 1.02). Mostramos ambos en las tablas.
- **Control 1 (Hora × lluvia):** la lluvia cae sobre todo en horas pico; comparamos cada hora lluviosa contra la **base seca de la misma zona, hora y tipo de día**.
- **Control 2 (Simultaneidad):** en 3 tormentas se subieron bonos; medimos el efecto puro de la lluvia en las **8 tormentas sin incentivo**.

---

## 1. Contexto de un Día Normal, Calendario y Eventos de Lluvia

En días secos, la operación muestra dos franjas donde la demanda supera el crecimiento de la flota: **almuerzo (12:00–14:00, ratio agregado 1.38)** y **cena (19:00–21:00, ratio agregado 1.25)**. En madrugada (00, 07 y 23 h) aparece un salto sintético de cambio de turno (4.2–6.8 repartidores para `< 1` pedido, ratio 0.12–0.20) ajeno a incentivos. Al revisar el calendario en seco, la primera y segunda quincena resultan idénticas (8.79 vs. 8.94 pedidos/h; ratio agregado 0.94 vs. 0.95; 4% saturadas), descartando efecto quincenal; en fin de semana la demanda sube de forma pareja (+8% a +11%) en todos los perfiles urbanos.

![Curva horaria en día seco](figuras/ctx_curva_horaria.png)

> **Figura 0 (Contexto):** Las líneas comparan pedidos vs. repartidores durante las 24 h en seco y las barras muestran cuándo el ratio agregado supera el techo saludable de 1.2 (franjas sombreadas 12–14 h y 19–21 h).

### Los 11 eventos de lluvia identificados (precipitación ≥ 0.5 mm/h)

| ID | Fecha | Inicio | Duración | Lluvia máx (mm/h) | Earnings medio | Ratio base | Ratio prom. | Ratio agg. | % Saturadas | ¿Incentivado? |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | 2024-03-02 | 02:00 | 1 h | 0.5 | 56.1 MXN | 0.46 | 0.50 | **0.50** | 0% | **No** |
| 2 | 2024-03-05 | 14:00 | 5 h | 10.1 | 56.3 MXN | 0.92 | 1.84 | **1.79** | 30% | **No** |
| 3 | 2024-03-07 | 17:00 | 1 h | 0.7 | 56.2 MXN | 0.79 | 0.78 | **0.80** | 0% | **No** |
| 4 | 2024-03-08 | 12:00 | 4 h | 8.4 | 56.6 MXN | 1.29 | 2.39 | **2.35** | 75% | **No** |
| 5 | 2024-03-12 | 15:00 | 1 h | 0.7 | 56.7 MXN | 0.77 | 0.78 | **0.78** | 0% | **No** |
| 6 | 2024-03-12 | 19:00 | 4 h | 10.3 | 93.4 MXN | 1.24 | 1.06 | **1.07** | 0% | **Sí** |
| 7 | 2024-03-15 | 10:00 | 5 h | 6.1 | 72.6 MXN | 1.30 | 1.33 | **1.37** | 4% | **Sí** |
| 8 | 2024-03-20 | 18:00 | 4 h | 8.8 | 81.3 MXN | 1.20 | 1.15 | **1.17** | 2% | **Sí** |
| 9 | 2024-03-25 | 08:00 | 1 h | 0.7 | 56.8 MXN | 0.62 | 0.62 | **0.60** | 0% | **No** |
| 10 | 2024-03-25 | 12:00 | 3 h | 3.8 | 56.5 MXN | 1.46 | 2.13 | **2.10** | 88% | **No** |
| 11 | 2024-03-28 | 16:00 | 7 h | 10.3 | 56.2 MXN | 1.04 | 2.03 | **2.02** | 48% | **No** |

---

## P1 · ¿En qué horas del día y en qué zonas la operación alcanza niveles críticos de saturación?

> **Respuesta directa:** En días secos la saturación crítica ocurre **únicamente en el almuerzo (12:00–14:00) y la cena (19:00–21:00)**, liderada en frecuencia por **San Nicolás (22%), MTY_Guadalupe (21%) y Mitras Centro (19%)**. Con lluvia, la saturación se extiende **de corrido entre las 12:00 y las 22:00**, concentrándose en **Carretera Nacional (68% en pico) y Santiago (58%)**.

**Variables y método:** Se cruzan `hour`, `zone`, `ratio` (`> 1.8`), `orders`, `connected_rt`, `precipitation_mm` y `pedidos_en_riesgo` (pedidos sobre `1.2 × RT`), separando condiciones secas vs. lluvia para no atribuir al horario un colapso climático. **Por qué este gráfico:** el mapa de calor cruza simultáneamente 14 zonas × 24 horas para ubicar dónde y cuándo ocurre el problema, mientras las barras cuantifican el volumen real afectado por franja.

![Saturación por zona y hora](figuras/p1_saturacion_zona_hora.png)

> **Figura 1 (P1):** Heatmap de % de horas saturadas (`ratio > 1.8`) por zona y hora, junto al volumen de pedidos en riesgo por franja en seco vs. lluvia.

| Franja horaria | Condición | Horas-zona | Pedidos prom. | RT prom. | Ratio prom. | Ratio agg. | % Saturadas | Pedidos en riesgo |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Almuerzo (12–14 h) | Sin lluvia | 1,120 | 25.3 | 18.4 | 1.46 | **1.38** | **21%** | 4,805 |
| Almuerzo (12–14 h) | Con lluvia (≥ 0.5 mm/h) | 140 | 29.6 | 14.2 | 2.28 | **2.09** | **69%** | 1,761 |
| Cena (19–21 h) | Sin lluvia | 1,134 | 23.3 | 18.5 | 1.33 | **1.26** | **11%** | 3,280 |
| Cena (19–21 h) | Con lluvia (≥ 0.5 mm/h) | 126 | 29.4 | 19.9 | 1.77 | **1.48** | **33%** | 808 |
| Resto del día | Sin lluvia | 7,322 | 4.2 | 6.0 | 0.59 | **0.69** | **0%** | 197 |
| Resto del día | Con lluvia (≥ 0.5 mm/h) | 238 | 9.2 | 9.1 | 1.11 | **1.01** | **5%** | 153 |

En total, **513 de 10,080 horas-zona (5.1%)** superan el umbral crítico, concentrando **13,657 pedidos (14.4% del mes)** y **11,003 pedidos en riesgo**. Solo 2 horas saturadas tuvieron `< 5` pedidos (descartando ruido de madrugada). *Regla al Módulo 2:* priorizar 12–14 h y 19–21 h, ampliar vigilancia a 08–22 h con lluvia y filtrar horas de volumen mínimo (`< 3` pedidos).

---

## P2 · ¿Qué variable externa se correlaciona con el deterioro del ratio y cuál es el mecanismo?

> **Respuesta directa:** La variable externa es la **precipitación (`precipitation_mm`)**, con correlación de **+0.50** frente al aumento del ratio al comparar contra días secos equivalentes de la misma zona y hora. Desde **0.5 mm/h** actúa mediante un **efecto tijera**: suben los pedidos (+13% a +27%) mientras se desconectan repartidores (-20% a -37%).

**Variables y método:** Se comparan `orders` y `connected_rt` frente a su base seca (`zone + hour + day_type`) dentro de los 8 eventos sin bono. **Por qué este gráfico:** las barras agrupadas muestran el movimiento opuesto de demanda y oferta en cada tramo de lluvia, y la curva confirma desde qué intensidad se cruza el umbral crítico de 1.8.

![Mecanismo en tijera de la lluvia](figuras/p2_mecanismo_lluvia.png)

> **Figura 2 (P2):** Cambio porcentual de pedidos y repartidores frente a su base seca (izquierda) y salto del ratio promedio respecto al umbral 1.8 (derecha).

| Intensidad de lluvia | Horas-zona | Δ Pedidos | Δ Repartidores | Ratio base | Ratio lluvia prom. | Ratio lluvia agg. | % Saturadas |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0-0.5 mm/h | 126 | +7% | -7% | 0.77 | 0.89 | **1.33** | 11% |
| 0.5-2 mm/h | 98 | +13% | -20% | 1.05 | 1.67 | **1.70** | 42% |
| 2-5 mm/h | 84 | +21% | -29% | 1.04 | 1.68 | **1.72** | 37% |
| 5-8 mm/h | 56 | +27% | -31% | 1.11 | 2.09 | **2.11** | 54% |
| >8 mm/h | 70 | +26% | -37% | 1.13 | 2.28 | **2.22** | 64% |

Debajo de 0.5 mm/h el impacto es marginal (ratio 0.89). Al coincidir con hora pico sin bono, la lluvia satura el **96% de las horas-zona (ratio 2.65, agregado 2.41)** frente a solo **7% fuera de pico (ratio 1.20)**, sin efecto anticipado ni residual en la hora previa o posterior (Δ ratio = -0.02 y +0.01). *Regla al Módulo 2:* umbral base de 0.5 mm/h modulado por franja horaria y sensibilidad zonal.

---

## P3 · ¿Todas las zonas responden igual? Zonas más vulnerables y explicación

> **Respuesta directa:** **No, no responden igual.** **Santiago** y **Carretera Nacional** son críticas (sufren más del doble de deterioro que el centro), seguidas en nivel alto por **Santa Catarina** y **MTY_Apodaca_Huinalá**. La caída de repartidores explica el **96% de la brecha entre zonas (r = -0.98)**.

**Variables y método:** Se calcula el cambio del ratio (`ratio − ratio_base`) por zona en los 8 eventos sin incentivo, acotando la incertidumbre con **bootstrap por evento (2,000 réplicas, IC 90%)**. **Por qué este gráfico:** el ranking con barras de error muestra qué diferencias son robustas, y el panel divergente adjunto demuestra visualmente que la brecha nace de la oferta y no de la demanda.

![Sensibilidad a la lluvia por zona](figuras/p3_sensibilidad_zonas.png)

> **Figura 3 (P3):** Ranking de aumento del ratio bajo lluvia (IC 90% por evento) y descomposición en cambio de pedidos vs. repartidores por zona.

| Zona | Nivel | Ratio base | Ratio lluvia | Δ Ratio [IC 90%] | Δ Pedidos | Δ RT | % Sat. | Descripción oficial (`ZONE_INFO`) |
|---|---|---:|---:|---|---:|---:|---:|---|
| **Santiago** | Crítica | 1.00 | 2.61 | +1.61 [0.75, 2.03] | +20% | **-46%** | 78% | Mountain/rural south – highway access only (~500m elevation) |
| **Carretera Nacional** | Crítica | 1.03 | 2.21 | +1.18 [0.75, 1.41] | +24% | **-39%** | 65% | Highway corridor south – open roads, fast-food clusters |
| **Santa Catarina** | Alta | 1.07 | 1.98 | +0.91 [0.49, 1.11] | +18% | **-32%** | 43% | Western suburb, hilly terrain (~150m above valley) |
| **MTY_Apodaca_Huinalá** | Alta | 0.97 | 1.81 | +0.84 [0.43, 1.17] | +18% | **-30%** | 39% | Industrial/logistics northern zone |
| **Independencia** | Normal | 1.04 | 1.74 | +0.70 [0.42, 0.86] | +21% | **-27%** | 43% | Working-class neighbourhood, high order density |
| **Escobedo** | Normal | 1.07 | 1.76 | +0.69 [0.45, 0.82] | +27% | **-24%** | 43% | Northern residential suburb |
| **San Pedro** | Normal | 1.05 | 1.73 | +0.68 [0.42, 0.82] | +21% | **-23%** | 43% | Affluent municipality, high average ticket (~100m above valley) |
| **La Fe** | Normal | 1.00 | 1.67 | +0.67 [0.46, 0.83] | +23% | **-27%** | 35% | Eastern residential zone |
| **Apodaca Centro** | Normal | 1.09 | 1.75 | +0.66 [0.39, 0.77] | +18% | **-23%** | 43% | Suburban municipality, industrial mix |
| **San Nicolás** | Normal | 1.07 | 1.71 | +0.64 [0.37, 0.80] | +19% | **-23%** | 39% | Large residential municipality |
| **Centro** | Normal | 1.05 | 1.65 | +0.60 [0.37, 0.71] | +19% | **-22%** | 43% | Downtown Monterrey – high-density commercial/residential |
| **MTY_Guadalupe** | Normal | 1.10 | 1.69 | +0.59 [0.38, 0.69] | +22% | **-21%** | 43% | Eastern municipality, mixed residential |
| **Cumbres Poniente** | Normal | 1.06 | 1.63 | +0.57 [0.30, 0.72] | +17% | **-23%** | 35% | Residential west, newer developments (~80m above valley) |
| **Mitras Centro** | Normal | 1.08 | 1.63 | +0.55 [0.32, 0.65] | +16% | **-21%** | 43% | Traditional residential/commercial neighbourhood |

**Datos oficiales vs. interpretación física:** La columna oficial `description` describe a *Santiago* como zona rural/montañosa (~500 m de elevación) con acceso único por autopista (y opera con apenas 4–8 RT en seco) y a *Carretera Nacional* como corredor carretero abierto al sur. La hipótesis de que las pendientes, distancias largas y riesgo vial disuaden a los repartidores durante tormentas es consistente con el dato, pero requeriría telemetría GPS para validarse en campo.

---

## P4 · ¿El nivel de earnings está bien calibrado? Periodos con gasto ineficiente y días exactos

> **Respuesta directa:** **No, no está bien calibrado, y sí hay periodos claros de gasto ineficiente.** Se detectan tres fallas: **(1) bonos altos sin riesgo en 4 días secos exactos**, **(2) omisión de incentivos en 4 tormentas** y **(3) tarifas fijas en pesos** que no se ajustan al cambiar la hora durante una misma lluvia.

**Variables y método:** Juzgar un incentivo mirando si el ratio final quedó bajo es un error causal (el 12 mar 20:00 h se pagaron 93 MXN y el ratio quedó en 1.18 porque el bono evitó el colapso). Evaluamos cada hora según el **riesgo previo** frente a la tarifa mediana seca de esa zona y hora (`earnings_ref`). En hora pico seca, activar el recargo normal (~72.6 MXN) reduce la saturación de 35.5% a **0.0%**, por lo que no es ineficiente; el gasto ineficiente real ocurre en campañas fuera de pico sin lluvia. **Por qué este gráfico:** ubica en el calendario de 30 días cuándo se gastó sin riesgo frente a qué días colapsaron por falta de bono.

![Calibración diaria de earnings](figuras/p4_calibracion_earnings.png)

> **Figura 4 (P4):** Prima diaria clasificada por riesgo previo (arriba) y horas-zona saturadas por falta de incentivo durante lluvias (abajo).

### 1) Días exactos con gasto ineficiente (seco fuera de pico)

| Fecha | Horario | Pago | Ref. | Ratio base | Ratio prom. | Ratio agg. | Sobre-oferta | Prima desperdiciada |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2024-03-03 (Domingo) | 08:00–11:00 | 85.7 MXN | 54.6 MXN | 0.73 | 0.39 | **0.40** | 69% | **8,174 MXN** |
| 2024-03-07 (Jueves) | 15:00–17:00 | 84.9 MXN | 54.7 MXN | 0.76 | 0.39 | **0.40** | 96% | **6,396 MXN** |
| 2024-03-14 (Jueves) | 09:00–12:00 | 85.4 MXN | 54.5 MXN | 0.91 | 0.48 | **0.49** | 45% | **10,824 MXN** |
| 2024-03-22 (Viernes) | 15:00–18:00 | 85.9 MXN | 54.5 MXN | 0.77 | 0.40 | **0.41** | 98% | **10,287 MXN** |

Total en los 4 bloques: **35,681 MXN** de prima (98,552 MXN totales), más 17,847 MXN sobredimensionados en lluvias fuera de pico (12, 15 y 20 mar).

### 2) Días exactos con sub-incentivo bajo lluvia

| Fecha | Horas lluvia | H-zona sat. | Ratio base | Ratio prom. | Ratio agg. | Pedidos en riesgo |
|---|---:|---:|---:|---:|---:|---:|
| 2024-03-05 | 5 h | **21** | 0.94 | 1.93 | **1.90** | 354 |
| 2024-03-08 | 4 h | **42** | 1.32 | 2.46 | **2.40** | 698 |
| 2024-03-15 | 3 h | **1** | 1.42 | 1.62 | **1.62** | 111 |
| 2024-03-25 | 4 h | **37** | 1.26 | 1.78 | **1.90** | 500 |
| 2024-03-28 | 7 h | **46** | 1.07 | 2.11 | **2.10** | 726 |

**3) Trampa de monto fijo:** el 15 mar (11→12 h) dejar ~72 MXN al entrar almuerzo subió el ratio agregado de 0.93 a **1.59**; el 12 mar (21→22 h) dejar ~93 MXN tras cena generó sobre-pago (**0.69**).

---

## P5 · ¿Qué relación tiene earnings con la saturación? ¿Es simple o condicional?

> **Respuesta directa:** **Subir el nivel de earnings atrae repartidores y frena la saturación, pero NO es una relación simple:** depende de la hora, del clima y de la zona, y **actúa de forma instantánea sin memoria entre horas**.

**Variables y método:** La correlación simple de todo el mes (+0.10) está sesgada porque el sistema sube el pago cuando ya hay picos o lluvia. Al comparar igual zona, hora y tipo de día, la correlación real con el ratio es **-0.71 bajo lluvia** (-0.69 en seco) y **+0.90 con repartidores**. Complementamos con la recta dosis-respuesta en lluvia y con transiciones hora a hora (`t-1 → t`). **Por qué este gráfico:** la dispersión cuantifica cuántos repartidores suma cada peso de prima, y las burbujas comparan tormentas similares con y sin bono.

![Dosis-respuesta de earnings y saturación](figuras/p5_earnings_saturacion.png)

> **Figura 5 (P5):** Recuperación de flota por cada MXN de prima en lluvia (izquierda) y caída de saturación en tormentas comparables con bono vs. sin bono (derecha).

### Dinámica hora a hora (`t-1 → t`) en hora pico seca: respuesta inmediata sin inercia (rezago `t-1` = -0.010)

| Cambio de earnings (`t-1 → t`) | Casos | Pago `t-1 → t` | RT `t-1 → t` | Ratio `t-1 → t` | % Saturadas en `t` |
|---|---:|---|---|---|---|
| Baja (< -10 MXN) | 369 | 72.7 → 54.4 MXN | 21.7 → **13.9** | 1.11 → **1.75** | 40% |
| Estable | 719 | 65.7 → 65.5 MXN | 19.2 → **19.0** | 1.34 → **1.35** | 13% |
| Sube (> +10 MXN) | 368 | 54.5 → 72.8 MXN | 14.1 → **22.0** | 1.73 → **1.11** | 0% |

### Calibración recomendada ("de X a Y MXN") en lluvia en hora pico para volver a ratio 1.20 (Top 8 zonas)

| Zona | Sensibilidad | Ratio base | Ratio sin bono | Caída RT sin bono | Ref. pico (X) | Prima necesaria | Recomendado (Y) |
|---|---|---:|---:|---:|---:|---:|---:|
| **Santiago** | Crítica | 1.41 | **3.74** | -53% | 67.0 MXN | +33.1 MXN | **100.1 MXN** |
| **Carretera Nacional** | Crítica | 1.42 | **3.15** | -47% | 68.2 MXN | +31.9 MXN | **100.1 MXN** |
| **Santa Catarina** | Alta | 1.42 | **2.85** | -41% | 68.6 MXN | +29.4 MXN | **98.0 MXN** |
| **Escobedo** | Normal | 1.47 | **2.49** | -32% | 67.2 MXN | +28.5 MXN | **95.6 MXN** |
| **Apodaca Centro** | Normal | 1.48 | **2.59** | -34% | 68.0 MXN | +28.4 MXN | **96.4 MXN** |
| **San Nicolás** | Normal | 1.48 | **2.55** | -32% | 68.0 MXN | +28.4 MXN | **96.4 MXN** |
| **San Pedro** | Normal | 1.40 | **2.56** | -36% | 67.9 MXN | +28.2 MXN | **96.1 MXN** |
| **MTY_Guadalupe** | Normal | 1.49 | **2.42** | -29% | 69.3 MXN | +28.0 MXN | **97.3 MXN** |

---

## 7. Conexión Directa con el Módulo 2 y Limitaciones

El Módulo 1 entrega cuatro archivos puente en `modulo1_diagnostico/data/insights/` que parametrizan directamente las reglas del Motor de Alertas (`modulo2_motor_alertas/src/reglas.py`): `base_operativa_zona_hora.csv` (línea base y tarifa X), `efecto_lluvia_zona_bin.csv` (proyección de ratio por intensidad), `sensibilidad_zona.csv` (umbrales diferenciados Crítica/Alta/Normal) y `respuesta_earnings.csv` (cálculo exacto de Y hacia ratio 1.2 con activación *just-in-time* a 1–2 h y solo pre-alerta a 3 h). **Limitaciones:** el dataset histórico es sintético, tiene lluvia uniforme en las 14 zonas (resuelto en producción con Open-Meteo por centroide), solo 11 eventos de lluvia y 2 polígonos truncados en origen (reparados en `01_proceso_etl.ipynb`).
