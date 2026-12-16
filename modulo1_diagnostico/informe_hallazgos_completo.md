# Módulo 1: informe completo de hallazgos

**Rappi · Diagnóstico operacional · Monterrey**

| Dato | Detalle |
|---|---|
| **Alcance** | 1–30 de marzo de 2024 · 14 zonas · 10,080 horas-zona · 95,158 pedidos (datos sintéticos) |
| **Métrica central** | Ratio = pedidos ÷ repartidores conectados: `< 0.5` sobre-oferta · `0.9–1.2` sano · `> 1.8` saturación |
| **Reproducir** | `01_proceso_etl.ipynb` (datos) → `02_diagnostico_p1_p5.ipynb` (este análisis) → `data/insights/` (tablas para el Módulo 2) |

## 0. Método

**Ratio promedio y ratio agregado.** El promedio de ratios da el mismo peso a una hora de madrugada con 2 pedidos y 1 repartidor (2.00) que a una hora pico con 50 y 50 (1.00); el promedio de las dos es 1.50. El ratio agregado suma antes de dividir (52 ÷ 51 = 1.02) y mide la presión real sobre la flota. Las tablas muestran los dos.

**Tres variables confusoras controladas.** Cada hora con lluvia se compara contra su **base comparable**: la misma zona y hora, en seco y a tarifa base.

| Confusora | Por qué importa | Cómo se controla |
|---|---|---|
| Hora del día | Llueve más en horas pico, que ya tienen más demanda | Misma zona y hora en seco |
| Bonos en tormenta | En 3 de las 11 lluvias se pagó un bono que amortiguó el ratio | El efecto de la lluvia se mide en los **8 eventos sin bono** |
| Recargo de hora pico | En pico seco conviven dos tarifas, ~54.5 y ~72.6 MXN. Las tormentas sin bono se pagaron a tarifa base | Base seca **a tarifa base** (≤ 62 MXN). Sin este control, la caída de flota por lluvia en pico parece de −37 %; con él es de **−18 %** |

**Incertidumbre.** Los intervalos de 90 % remuestrean **eventos completos**, no horas: las horas de una misma tormenta no son independientes.

**Términos:**
- **Pedidos en riesgo:** `max(0, pedidos − 1.2 × repartidores)`, es decir, los pedidos por encima de la capacidad sana.
- **Hora con lluvia:** ≥ 0.5 mm/h. Por debajo es llovizna.
- **Hora pico:** 12–14 h y 19–21 h.

## 1. Contexto: un día seco y los 11 eventos de lluvia

En seco hay dos picos de demanda:
- **almuerzo** (12–14 h), con ratio agregado 1.38;
- **cena** (19–21 h), con 1.25.

El resto del día está equilibrado o con sobre-oferta. Los saltos de repartidores a las 00, 07 y 23 h son cambios de turno sin pedidos.

El calendario no explica la saturación:
- las quincenas tienen el mismo volumen (8.79 frente a 8.94 pedidos por hora) y el mismo ratio agregado (0.98 frente a 1.00);
- el fin de semana sube la demanda 8–11 %, parejo en todos los perfiles urbanos.

![Curva horaria en día seco](figuras/ctx_curva_horaria.png)

*Figura 0. Pedidos y repartidores por hora en seco. Las franjas sombreadas son las horas en que el ratio agregado supera 1.2. Sirve para definir la hora pico con datos y no por convención.*

**El recargo de hora pico decide la saturación en seco.** Dentro de una misma fecha y hora, unas zonas tuvieron recargo y otras no (pasó en el 100 % de las fechas-hora pico). Eso acerca la comparación a un experimento natural.

| Pico seco | Horas-zona | Pago medio | Pedidos | Repartidores | Ratio agregado | % saturadas |
|---|---:|---:|---:|---:|---:|---:|
| Tarifa base (≤ 62 MXN) | 977 | 54.5 MXN | 24.0 | 14.0 | **1.72** | **36 %** |
| Con recargo (> 62 MXN) | 1,235 | 72.6 MXN | 24.5 | 22.0 | **1.11** | **0 %** |

La demanda es la misma; cambia la flota.

**Los 11 eventos de lluvia:**

| # | Fecha | Inicio | Horas | Lluvia máx. | Pago medio | Ratio base | Ratio agregado | % saturadas | Bono |
|---:|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | 2 mar | 02:00 | 1 | 0.5 | 56.1 | 0.42 | 0.50 | 0 % | No |
| 2 | 5 mar | 14:00 | 5 | 10.1 | 56.3 | 0.99 | 1.79 | 30 % | No |
| 3 | 7 mar | 17:00 | 1 | 0.7 | 56.2 | 0.80 | 0.80 | 0 % | No |
| 4 | 8 mar | 12:00 | 4 | 8.4 | 56.6 | 1.54 | **2.35** | **75 %** | No |
| 5 | 12 mar | 15:00 | 1 | 0.7 | 56.7 | 0.80 | 0.78 | 0 % | No |
| 6 | 12 mar | 19:00 | 4 | 10.3 | **93.4** | 1.47 | 1.07 | 0 % | **Sí** |
| 7 | 15 mar | 10:00 | 5 | 6.1 | **72.6** | 1.50 | 1.37 | 4 % | **Sí** |
| 8 | 20 mar | 18:00 | 4 | 8.8 | **81.3** | 1.43 | 1.17 | 2 % | **Sí** |
| 9 | 25 mar | 08:00 | 1 | 0.7 | 56.8 | 0.61 | 0.60 | 0 % | No |
| 10 | 25 mar | 12:00 | 3 | 3.8 | 56.5 | 1.79 | **2.10** | **88 %** | No |
| 11 | 28 mar | 16:00 | 7 | 10.3 | 56.2 | 1.18 | **2.02** | **48 %** | No |

Las tormentas sin bono se pagaron a tarifa base: no tuvieron ni siquiera el recargo habitual de hora pico.

## P1 · ¿En qué horas y zonas hay saturación crítica?

> **Respuesta.** Solo en almuerzo (12–14 h) y cena (19–21 h). Dos de cada tres horas saturadas son horas pico sin lluvia pagadas a tarifa base.

**Cuánto:**
- 513 de 10,080 horas-zona (5.1 %) superan el ratio 1.8. Concentran **13,657 pedidos**, el 14.4 % del mes.
- En el mes, **11,003 pedidos** quedaron por encima de la capacidad sana (1.2) y **2,101** por encima de 1.8.
- Solo 2 horas saturadas tienen menos de 5 pedidos: no es ruido de madrugada.

![Saturación por zona y hora](figuras/p1_saturacion_zona_hora.png)

*Figura 1. Mapa de calor zona × hora del % de horas saturadas y origen de las 513 horas saturadas. El mapa muestra dónde y cuándo ocurre; las barras, por qué.*

| Franja | Condición | Horas-zona | Ratio promedio | Ratio agregado | % saturadas | Pedidos en riesgo |
|---|---|---:|---:|---:|---:|---:|
| Almuerzo 12–14 h | Seco | 1,120 | 1.46 | 1.38 | 21 % | 4,805 |
| Almuerzo 12–14 h | Lluvia | 140 | 2.28 | **2.09** | **69 %** | 1,761 |
| Cena 19–21 h | Seco | 1,134 | 1.33 | 1.26 | 11 % | 3,280 |
| Cena 19–21 h | Lluvia | 126 | 1.77 | 1.48 | 33 % | 808 |
| Resto del día | Seco | 7,322 | 0.59 | 0.69 | 0 % | 197 |
| Resto del día | Lluvia | 238 | 1.11 | 1.01 | 5 % | 153 |

**Origen de las 513 horas saturadas:**

| Origen | Horas | % |
|---|---:|---:|
| Pico seco a tarifa base | 348 | 68 % |
| Pico seco con recargo | 0 | 0 % |
| Lluvia (≥ 0.5 mm/h) | 151 | 29 % |
| Llovizna (también en pico a tarifa base) | 14 | 3 % |

Contando la llovizna, **362 de 513 (71 %) son hora pico sin recargo**.

**Dónde:**
- **En seco,** encabezan San Nicolás (22 % de sus horas pico), Guadalupe (21 %) y Mitras Centro (19 %). Las diferencias entre zonas **no son significativas** (11–23 %, prueba de permutación p ≈ 0.17): en seco es un problema de toda la ciudad.
- **Con lluvia en pico,** encabezan **Carretera Nacional (68 %)** y **Santiago (58 %)**.

## P2 · ¿Qué variable externa deteriora el ratio y cómo actúa?

> **Respuesta.** La precipitación. Frente a la misma zona y hora en seco, su correlación con el aumento del ratio es **+0.41**. La correlación simple, de +0.32, mezcla lluvia con hora pico. Actúa en tijera: sube la demanda y baja la oferta a la vez.

![Mecanismo en tijera](figuras/p2_mecanismo_lluvia.png)

*Figura 2. Cambio de pedidos y de repartidores por intensidad de lluvia, y el ratio con lluvia frente a su base. Las barras opuestas muestran la tijera; el panel derecho, cuánto se acerca cada tramo al umbral de 1.8.*

| Lluvia | Horas-zona | Δ pedidos | Δ repartidores | Ratio base | Ratio con lluvia | % saturadas |
|---|---:|---:|---:|---:|---:|---:|
| < 0.5 mm/h (llovizna) | 126 | +7 % | +1 % | 0.86 | 0.89 | 11 % |
| 0.5–2 mm/h | 98 | +13 % | −9 % | 1.19 | 1.67 | 42 % |
| 2–5 mm/h | 84 | +21 % | −19 % | 1.16 | 1.68 | 37 % |
| 5–8 mm/h | 56 | +27 % | −22 % | 1.26 | 2.09 | 54 % |
| > 8 mm/h | 70 | +26 % | −25 % | 1.32 | 2.28 | 64 % |

**La hora decide el impacto.** La saturación no sube en rampa con la lluvia; es un escalón que depende de la hora y de la zona.

| Lluvia sin bono | Horas-zona | Δ flota (base mezclada) | Δ flota (base comparable) | Ratio base | Ratio con lluvia | % saturadas |
|---|---:|---:|---:|---:|---:|---:|
| Fuera de pico | 182 | −20 % | **−16 %** | 0.77 | 1.20 | 7 % |
| En hora pico | 140 | −37 % | **−18 %** | 1.74 | **2.65** | **96 %** |

- **En pico,** cualquier lluvia desde 0.5 mm/h satura.
- **Fuera de pico,** casi solo saturan Santiago y Carretera Nacional, y desde ~2 mm/h.
- **Antes y después de la lluvia** no hay efecto: Δ ratio de −0.08 la hora previa y −0.03 la siguiente.

**Corrección de rigor.** Contra una base que mezcla horas con y sin recargo, la flota en pico parece caer 37 %; contra la base a tarifa base cae 18 %. Esos 19 puntos no los causa la lluvia: son el recargo que esas tormentas no tuvieron. El efecto de la lluvia es real, pero es la mitad de lo que parecía.

## P3 · ¿Todas las zonas responden igual?

> **Respuesta.** No. Santiago y Carretera Nacional son críticas. Santa Catarina y Apodaca Huinalá quedan en vigilancia. Las otras 10 responden de forma parecida.

![Sensibilidad por zona](figuras/p3_sensibilidad_zonas.png)

*Figura 3. Aumento del ratio con lluvia por zona, con intervalo de 90 % por evento, y Δ pedidos frente a Δ repartidores. El ranking muestra qué diferencias son robustas; el panel derecho, que la diferencia está en la oferta.*

| Zona | Nivel | Ratio base → con lluvia | Δ ratio [IC 90 %] | Δ pedidos | Δ repartidores | % saturadas |
|---|---|---|---|---:|---:|---:|
| **Santiago** | Crítica | 1.12 → 2.61 | +1.49 [0.61, 1.91] | +20 % | **−40 %** | 78 % |
| **Carretera Nacional** | Crítica | 1.17 → 2.21 | +1.04 [0.62, 1.27] | +24 % | **−30 %** | 65 % |
| Santa Catarina | Alta (vigilancia) | 1.21 → 1.98 | +0.77 [0.37, 0.96] | +18 % | −23 % | 43 % |
| Apodaca Huinalá | Alta (vigilancia) | 1.13 → 1.81 | +0.68 [0.32, 0.95] | +18 % | −20 % | 39 % |
| Escobedo | Normal | 1.17 → 1.76 | +0.58 [0.38, 0.70] | +27 % | −15 % | 43 % |
| Independencia | Normal | 1.17 → 1.74 | +0.57 [0.29, 0.72] | +21 % | −17 % | 43 % |
| San Pedro | Normal | 1.19 → 1.73 | +0.55 [0.32, 0.66] | +21 % | −12 % | 43 % |
| Apodaca Centro | Normal | 1.22 → 1.75 | +0.53 [0.29, 0.64] | +18 % | −14 % | 43 % |
| La Fe | Normal | 1.17 → 1.67 | +0.50 [0.32, 0.64] | +23 % | −14 % | 35 % |
| San Nicolás | Normal | 1.23 → 1.71 | +0.48 [0.24, 0.61] | +19 % | −12 % | 39 % |
| Guadalupe | Normal | 1.24 → 1.69 | +0.45 [0.24, 0.54] | +22 % | −10 % | 43 % |
| Centro | Normal | 1.21 → 1.65 | +0.45 [0.24, 0.55] | +19 % | −10 % | 43 % |
| Cumbres Poniente | Normal | 1.19 → 1.63 | +0.44 [0.15, 0.59] | +17 % | −13 % | 35 % |
| Mitras Centro | Normal | 1.24 → 1.63 | +0.39 [0.21, 0.49] | +16 % | −9 % | 43 % |

**Qué es robusto.** Con solo 8 eventos, los intervalos son amplios. Aun así, los límites inferiores de Santiago (+0.61) y de Carretera Nacional (+0.62) superan el valor central de todas las zonas normales (máximo +0.58).

**Qué no lo es.** Santa Catarina y Apodaca Huinalá no se separan con significancia de las normales. Por eso el nivel "Alta" (Δ ratio 0.65–1.0) es de vigilancia, no un hallazgo estadístico. En hora pico no cambia nada en el motor: allí todas las zonas alertan desde 0.5 mm/h.

**Dónde está la diferencia.** Los pedidos suben parecido en toda la ciudad, entre +16 % y +27 %. Lo que cambia es cuántos repartidores se desconectan: la correlación entre zonas es de −0.99 y el 97 % de la diferencia está en la oferta. Es una descomposición contable: dice dónde está la diferencia, no qué la causa.

**Por qué: dos hipótesis que con 14 zonas no se pueden separar.**
1. **Flota chica:** las zonas con menos repartidores base en pico pierden más (Spearman 0.78). Santiago y Apodaca Huinalá tienen 7.3; Centro, 23.9.
2. **Relieve y acceso:** según la descripción oficial de la zona, Santiago es *"Mountain/rural south, highway access only (~500 m elevation)"* y Carretera Nacional, *"Highway corridor south, open roads"*.

Distinguirlas requiere telemetría GPS o más ciudades. Los atributos de relieve de las tablas son supuestos del analista, derivados de esa descripción.

**Resiste a la corrección.** Con la base anterior, Santiago perdía "46 %" y Carretera Nacional "39 %". La magnitud bajó, pero el ranking se mantiene.

## P4 · ¿Está bien calibrado el earnings a lo largo del mes?

> **Respuesta.** No. Se pagó de más donde no había riesgo y faltó pago donde sí lo había. La falla más grande no es la lluvia: es la hora pico pagada a tarifa base.

**Método.** Juzgar un pago por el ratio que resultó es un error. Un bono que funciona deja el ratio bajo *porque* evitó la saturación: el 12 de marzo a las 20 h se pagaron 93 MXN y el ratio quedó en 1.18. Por eso cada hora se clasifica por el riesgo que tenía **antes** de pagar, y la prima se mide sobre la tarifa base.

![Calibración de earnings](figuras/p4_calibracion_earnings.png)

*Figura 4. Arriba, la prima diaria según su uso; abajo, las horas saturadas por falta de incentivo en los mismos 30 días. Al compararlas se ve que el gasto sin riesgo y la falta de pago caen en días distintos.*

**1. Pago sin riesgo (seco, fuera de pico) en 4 días exactos.** En las 14 zonas:

| Fecha | Horario | Pago | Tarifa base | Ratio agregado | Sobre-oferta | Prima |
|---|---|---:|---:|---:|---:|---:|
| Dom 3 mar | 08:00–11:00 | 85.7 | 54.3 | 0.40 | 69 % | 8,261 MXN |
| Jue 7 mar | 15:00–17:00 | 84.9 | 54.2 | 0.40 | 96 % | 6,499 MXN |
| Jue 14 mar | 09:00–12:00 | 85.4 | 54.2 | 0.49 | 45 % | 10,928 MXN |
| Vie 22 mar | 15:00–18:00 | 85.9 | 54.1 | 0.41 | 98 % | 10,423 MXN |

Total: **36,111 MXN de prima** sin efecto útil. Además hubo 16,437 MXN de bono en lluvias fuera de pico (12, 15 y 20 de marzo), donde el ratio quedó en 0.78.

**2. Tormentas sin bono:**

| Fecha | Horas de lluvia | Horas-zona saturadas | Ratio agregado | Pedidos en riesgo |
|---|---:|---:|---:|---:|
| 5 mar | 5 | 21 | 1.79 | 355 |
| 8 mar | 4 | 42 | 2.35 | 699 |
| 25 mar | 4 | 37 | 1.87 | 500 |
| 28 mar | 7 | 47 | 2.02 | 735 |

Total: **147 horas saturadas y 2,289 pedidos en riesgo**.

**3. Pico sin recargo, casi todos los días.**
- 977 horas-zona secas, el 44 % del pico seco.
- 348 saturadas: el **68 % de todas las del mes**.
- 7,068 pedidos en riesgo: el 64 %.
- Con recargo se saturaron 0 de 1,235.

Poner el recargo observado (+18 MXN) en esas horas costaría **~424 k MXN**: el 7.2 % del gasto del mes (5.9 M MXN), unos 60 MXN por pedido en riesgo. El pago sin riesgo (36 k MXN) cubre solo el 9 %: reasignarlo no alcanza, hay que priorizar zonas y horas.

**4. Montos fijos que no siguen a la hora.**
- El 15 de marzo se mantuvieron ~72 MXN al entrar al almuerzo y no alcanzaron: el ratio pasó de 0.93 a 1.59.
- El 12 de marzo se mantuvieron ~93 MXN a las 22 h, ya fuera de pico, y sobraron: el ratio quedó en 0.69.

**El calendario no es el problema.** Entre quincenas, la prima diaria y el ratio agregado son parecidos (1.02 frente a 1.04), y lo mismo entre semana y fin de semana.

**Límite.** El efecto del recargo es observacional. Que en la misma fecha y hora unas zonas lo tuvieran y otras no lo acerca a un experimento natural, pero no prueba causalidad.

## P5 · ¿Qué relación tiene el earnings con la saturación?

> **Respuesta.** Pagar más atrae repartidores y reduce la saturación, pero la relación no es simple: depende de la lluvia, la hora y la zona, y dura solo mientras se paga.

**La correlación bruta engaña.** Es de +0.10 porque el pago se sube cuando ya hay riesgo (causalidad inversa). Comparando la misma zona, hora y tipo de día:

| | Con lluvia | En seco |
|---|---:|---:|
| Correlación con los repartidores | +0.90 | +0.85 |
| Correlación con el ratio | **−0.71** | −0.69 |

![Earnings y saturación](figuras/p5_earnings_saturacion.png)

*Figura 5. A la izquierda, la dosis-respuesta: MXN sobre la tarifa base frente al cambio de repartidores. A la derecha, tormentas de intensidad parecida con y sin bono. La recta da el k que usa el motor; las burbujas, la evidencia directa.*

**Cuánto atrae cada MXN.** Con lluvia, Δ repartidores = −0.223 + **0.0278** × (pago − tarifa base), con r = 0.92 y n = 504 horas-zona. Es decir:
- cada MXN suma **2.78 % de la flota base** (IC 90 % por evento: 2.44–2.99 %);
- sin pago extra, la lluvia quita 22 %.

**La pendiente es estable:**
- con lluvia, 0.0280 en pico y 0.0276 fuera de pico;
- en seco, 0.0302 y 0.0313.

**Depende de la hora:**

| Extra sobre la tarifa base | Fuera de pico con lluvia: % saturadas | En pico con lluvia: % saturadas |
|---|---:|---:|
| < 5 MXN | 8 % | 98 % |
| 5–15 MXN | 3 % | 68 % |
| 15–22 MXN | 0 % | 6 % |
| 22–30 MXN | 0 % | 2 % |
| > 30 MXN | 0 % | 0 % |

**Sin memoria.** En pico seco, subir el pago (de 54.5 a 72.8 MXN) suma ~8 repartidores **en esa misma hora** y el ratio pasa de 1.73 a 1.11. Bajarlo los pierde en la hora siguiente: el ratio pasa de 1.11 a 1.75. En la regresión con rezago, la hora anterior no tiene efecto propio (coeficiente −0.010). Pagar horas antes de la lluvia es gasto sin efecto.

**Pago necesario en pico con lluvia** para volver al ratio 1.2, con tope de 97 MXN (el máximo pagado en el mes):

| Zona | Nivel | Ratio sin bono | Tarifa base (X) | Pago necesario (Y) |
|---|---|---:|---:|---:|
| Santiago | Crítica | 3.74 | 53.9 | **93.0** |
| Carretera Nacional | Crítica | 3.15 | 54.5 | **92.7** |
| Santa Catarina | Alta | 2.85 | 54.6 | 90.3 |
| Apodaca Centro | Normal | 2.59 | 55.2 | 88.6 |
| San Pedro | Normal | 2.56 | 55.0 | 87.9 |
| San Nicolás | Normal | 2.55 | 53.2 | 87.4 |
| Centro | Normal | 2.43 | 54.5 | 86.8 |
| Cumbres Poniente | Normal | 2.28 | 54.5 | 81.1 |

Las tormentas pagadas a 73–93 MXN saturaron el 0–4 % de sus horas. Las de intensidad parecida sin bono, entre el 30 y el 88 %.

**Sesgo declarado.** En las lluvias "sin bono" se pagó, en promedio, 2.1 MXN sobre la tarifa base. Por eso el efecto neto de la lluvia es de −22 % y no de −17 %, y el Y calculado puede quedar ~2 MXN corto. Corregirlo no mejora el backtest del Módulo 2.

## Conexión con el Módulo 2 y límites

| Tabla (`data/insights/`) | Contenido | Uso en el motor |
|---|---|---|
| `base_operativa_zona_hora.csv` | Pedidos (zona × hora × tipo de día), repartidores y tarifa base (zona × hora) | Base del ratio proyectado y la X de "de X a Y MXN" |
| `efecto_lluvia_bin.csv` | Δ pedidos y Δ repartidores por intensidad (8 eventos sin bono) | Ratio proyectado por intensidad |
| `sensibilidad_zona.csv` | Δ repartidores, Δ ratio con IC 90 % y nivel por zona | Ajuste por zona y umbral de lluvia diferenciado |
| `respuesta_earnings.csv` | Repartidores por MXN (k, con IC) y pago necesario | Cálculo de Y |

**Reglas que el motor toma de aquí:**
- vigilar 12–14 h y 19–21 h;
- en pico, alertar con cualquier lluvia; fuera de pico, solo en zonas críticas desde ~2 mm/h;
- decidir 1–2 h antes, pero pagar solo desde la hora de la lluvia;
- objetivo explícito: llevar el ratio a 1.2.

**Límites:**
1. **Datos sintéticos de un mes:** 11 lluvias, de las cuales 3 tuvieron bono. Los intervalos por evento reflejan esa incertidumbre.
2. **La lluvia es igual en las 14 zonas,** así que no hay evidencia de lluvias localizadas. En producción, Open-Meteo consulta cada zona.
3. **Todo es observacional:** los efectos del recargo y del bono se infieren comparando horas, sin un experimento controlado.
4. **La explicación física** (relieve o flota chica) es una hipótesis.
5. **Artefactos del dataset:** saltos de repartidores a las 00, 07 y 23 h, y dos polígonos truncados en la fuente, reparados en `01_proceso_etl.ipynb`.
