# Resumen de Hallazgos e Impacto Operacional (Módulo 1)

**Rappi · Diagnóstico Operacional · Monterrey**

**Alcance:** 1–30 de marzo de 2024 · 14 zonas · 10,080 registros horarios · 95,158 pedidos · **Ratio** = Pedidos ÷ Repartidores (`< 0.5` sobre-oferta | `0.9–1.2` saludable | `> 1.8` saturación)

---

## Indicadores clave del diagnóstico

| Indicador | Impacto cuantificado |
|---|---|
| **13,657 pedidos (14.4%)** | Afectados en **513 horas saturadas** (5.1% del mes), dejando **11,003 pedidos en riesgo** sobre el límite saludable de 1.2. |
| **96% de saturación** | Cuando llueve (≥ 0.5 mm/h) en hora pico sin bono: el ratio promedio salta de **1.05** (día seco) a **2.65**. |
| **53,528 MXN en sobre-pagos** | **35,681 MXN** desperdiciados en 4 días secos tranquilos (+17,847 fuera de pico), frente a **4 tormentas sin bono**. |

---

## P1 · ¿En qué horas y zonas hay saturación crítica?

*Gráfico: mapa de calor zona × hora y barras de volumen*

**Respuesta directa:** En días secos, únicamente en almuerzo (12:00–14:00) y cena (19:00–21:00); con lluvia, de corrido entre 12:00 y 22:00. En seco lideran San Nicolás (22%), Guadalupe (21%) y Mitras Centro (19%); con lluvia pasan a ser Carretera Nacional (68% en pico) y Santiago (58%).

- **Impacto cuantificado:** 513 horas superan Ratio > 1.8 (13,657 pedidos, 11,003 en riesgo). En lluvia, la saturación en almuerzo salta de **21% a 69%** (ratio global 1.46 → 1.72) y en cena se triplica de **11% a 33%**.

## P2 · ¿Qué variable externa deteriora el ratio y cómo actúa?

*Gráfico: barras de cambio demanda/oferta y curva por intensidad*

**Respuesta directa:** La precipitación (mm/h de lluvia), con correlación de **+0.50** frente al deterioro del ratio al comparar contra días secos equivalentes de la misma zona y hora.

- **Mecanismo ("efecto tijera") e impacto:** Desde **0.5 mm/h** (menos es llovizna marginal) suben los pedidos (**+13% a +27%**) mientras se desconectan repartidores (**-20% a -37%**). El ratio pasa de 1.05 a **1.67** (0.5–2 mm/h), **2.09** (5–8 mm/h) y **2.28** (> 8 mm/h), saturando el **96%** de horas pico sin bono frente a 7% fuera de pico.

## P3 · ¿Todas las zonas responden igual a la lluvia? ¿Por qué?

*Gráfico: ranking de deterioro (IC 90%) y oferta vs. demanda*

**Respuesta directa:** No, no responden igual. Santiago y Carretera Nacional son críticas (más del doble de deterioro que el centro), seguidas por Santa Catarina y Apodaca Huinalá.

- **Por qué e impacto:** La demanda sube parejo (+16% a +27%), pero **la caída de repartidores explica el 96% de la brecha**: **Santiago** pierde **46% de su flota** (ratio 1.00 → **2.61**, 78% saturadas) y **Carretera Nacional** pierde **39%** (1.03 → **2.21**, 65% saturadas), vs. -21% en Centro (ratio 1.65). Se asocia a su baja flota base (4–8 RT), pendiente (~500 m) y acceso único carretero.

## P4 · ¿Está bien calibrado el nivel de earnings en el mes?

*Gráfico: serie diaria por tipo de gasto y horas sin bono*

**Respuesta directa:** No, no está bien calibrado, y sí hay periodos claros de gasto ineficiente. No hay desajuste por quincena ni fin de semana; falla por bonos altos sin riesgo, omisiones en tormenta y montos fijos sin ajuste horario.

- **Días exactos e impacto:**
  1. **Gasto ineficiente en seco:** **3 mar (08–11 h), 7 mar (15–17 h), 14 mar (09–12 h) y 22 mar (15–18 h)** pagaron ~85.5 MXN (normal ~54.5) sin lluvia ni pico, perdiendo **35,681 MXN de prima** (ratio 0.39–0.48), más 17,847 MXN excesivos fuera de pico (12, 15 y 20 mar).
  2. **Sub-incentivo:** **5, 8, 25 y 28 mar** sin bono en tormenta (147 h saturadas, 2,390 pedidos en riesgo).
  3. **Monto fijo:** 15 mar (11→12 h) quedó corto (0.93 → 1.59) y 12 mar (21→22 h) sobró (0.69).

## P5 · ¿Qué relación tiene earnings con la saturación? ¿Es simple?

*Gráfico: dispersión dosis-respuesta y tormentas con/sin bono*

**Respuesta directa:** Subir el pago atrae repartidores y frena la saturación, pero NO es una relación simple: depende de la hora, el clima y la zona, y actúa sin memoria entre horas.

- **Condiciones e impacto:** La correlación bruta (+0.10) engaña porque el pago sube cuando ya hay saturación; al comparar igual zona, hora y clima es **-0.71**. En lluvia, cada **+1 MXN** recupera **+2.83% de flota** (pagar 73–93 MXN bajó la saturación de 30%–88% a **0%–4%**), pero zonas críticas requieren ~100 MXN por su mayor fuga. Además, ±18 MXN mueve ±7.8 RT en esa misma hora y desaparece en la siguiente si baja el pago.

---

## Rigor metodológico y límites

- **Control horario:** comparación contra días secos de igual zona, hora y tipo de día.
- **Control de bonos:** aislamiento de las 8 tormentas sin incentivo frente a las 3 con bono; intervalos al 90% por evento.
- **Límites:** 30 días sintéticos con lluvia uniforme en las 14 zonas (11 lluvias); factores viales a validar con GPS.

## Entregables (`modulo1_diagnostico/`) y conexión con Módulo 2

- `01_proceso_etl.ipynb` y `src/etl.py`: limpian los 3 CSV originales (`data/raw/`), auditan calidad y reparan polígonos WKT hacia `data/processed/`.
- `02_diagnostico_p1_p5.ipynb` y `src/metricas.py`: desarrollo estadístico reproducible de **P1–P5** con fórmulas compartidas.
- `figuras/`, `resumen_hallazgos.pdf` / `resumen_hallazgos.md` e `informe_hallazgos_completo.pdf` / `informe_hallazgos_completo.md`: las 6 gráficas, esta síntesis de 1 página y el informe ilustrado (en versiones PDF y Markdown).
- `data/insights/` y `src/zonas.py` (→ Módulo 2): 4 tablas históricas (base seca, efecto lluvia, sensibilidad y elasticidad de pago) + mapeo WKT que alimentan `modulo2_motor_alertas/`.
