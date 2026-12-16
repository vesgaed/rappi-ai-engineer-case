# Resumen de hallazgos (Módulo 1)

**Rappi · Diagnóstico operacional · Monterrey, 1–30 de marzo de 2024**

| Alcance | Ratio = pedidos ÷ repartidores |
|---|---|
| 14 zonas · 10,080 horas-zona · 95,158 pedidos | `< 0.5` sobre-oferta · `0.9–1.2` sano · `> 1.8` saturación |

| Indicador | Qué significa |
|---|---|
| **513 horas saturadas · 13,657 pedidos (14.4 %)** | 11,003 pedidos por encima de la capacidad sana (1.2) y 2,101 por encima de 1.8. |
| **348 horas (68 %): pico seco sin recargo** | Con recargo de hora pico: 0 de 1,235 horas saturadas. |
| **Lluvia en pico sin bono: 36 % → 96 % saturadas** | El ratio pasa de 1.74 a 2.65; la flota cae 18 % y los pedidos suben 20 %. |

## P1 · ¿Cuándo y dónde hay saturación crítica?

**Solo en almuerzo (12–14 h) y cena (19–21 h).**
- **En seco:** el almuerzo satura el 21 % de sus horas y la cena el 11 %. Las diferencias entre zonas no son significativas (11–23 %, p ≈ 0.17): es un problema de toda la ciudad.
- **Con lluvia:** el almuerzo sube a 69 % y la cena a 33 %. Lideran Carretera Nacional (68 %) y Santiago (58 %).
- **Origen:** dos de cada tres horas saturadas son pico seco pagado a tarifa base.

## P2 · ¿Qué variable externa deteriora el ratio?

**La precipitación** (r = +0.41 con el aumento del ratio frente a la misma zona y hora en seco). Actúa en tijera: desde 0.5 mm/h los pedidos suben 13–27 % y los repartidores bajan 9–25 %.
- **En pico,** cualquier lluvia satura.
- **Fuera de pico,** solo satura en las zonas críticas desde ~2 mm/h.
- **Corrección de rigor:** contra una base que mezcla tarifas, la flota parecía caer 37 %. A tarifa base cae 18 %.

## P3 · ¿Todas las zonas responden igual?

**No.**
- **Santiago:** pierde 40 % de su flota (ratio 1.12 → 2.61, 78 % de sus horas saturadas).
- **Carretera Nacional:** pierde 30 % (1.17 → 2.21, 65 %).
- **Centro:** pierde 10 %.
- **Santa Catarina y Apodaca Huinalá:** quedan en vigilancia; no se separan con significancia de las demás.
- **Dónde está la diferencia:** los pedidos suben parecido en toda la ciudad; el 97 % de la diferencia entre zonas está en cuántos repartidores se desconectan.
- **Por qué (hipótesis):** flota base chica (7 repartidores en pico, frente a 24 en Centro) o relieve y acceso solo por carretera. Con 14 zonas no se pueden separar.

## P4 · ¿Está bien calibrado el earnings?

**No.**
1. **Pago sin riesgo:** 3 mar 08–11 h, 7 mar 15–17 h, 14 mar 09–12 h y 22 mar 15–18 h. Se pagaron ~85.5 MXN con ratio 0.40–0.49: **36,111 MXN de prima** sin efecto útil.
2. **Tormentas sin bono:** 5, 8, 25 y 28 mar, pagadas a ~56 MXN. Dejaron **147 horas saturadas** y 2,289 pedidos por encima de la capacidad sana.
3. **Pico sin recargo, casi todos los días:** 977 horas, 348 saturadas. Ponerles el recargo (+18 MXN) costaría ~424 k MXN, el 7 % del gasto del mes.

El calendario (quincena, fin de semana) no explica el desajuste.

## P5 · ¿Qué relación tiene el earnings con la saturación?

**No es simple.**
- **Relación real:** comparando la misma zona y hora, más pago significa más repartidores (r = +0.90) y menos ratio (r = −0.71). La correlación bruta (+0.10) engaña porque el pago sube cuando ya hay riesgo.
- **Con lluvia:** cada MXN sobre la tarifa base suma **2.78 % de la flota** (IC 90 % por evento: 2.44–2.99 %).
- **Sin memoria:** el efecto ocurre en la misma hora y desaparece al bajar el pago.
- **Implicaciones:** el pago debe regir desde la hora de la lluvia, no antes. En pico con lluvia hacen falta más de 22 MXN extra; fuera de pico bastan 5–15 MXN.

## Rigor y límites

**Tres confusoras controladas:**
- hora del día;
- bonos en 3 de las 11 lluvias;
- recargo de hora pico (base a tarifa base).

Los intervalos remuestrean **eventos**, no horas.

**Límites:**
- datos sintéticos de un mes;
- 8 lluvias sin bono;
- la lluvia es igual en las 14 zonas;
- todo es observacional;
- la explicación física de Santiago es una hipótesis.

**Al Módulo 2:** cuatro tablas en `data/insights/`: base, efecto de la lluvia, sensibilidad y respuesta al pago.
