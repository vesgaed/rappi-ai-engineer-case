# Justificación de umbrales y reglas del motor (Módulo 2)

**Insumos:**
- tablas de `modulo1_diagnostico/data/insights/`;
- los 14 polígonos de zona.

**Objetivo:** ratio proyectado ≤ 1.2, el techo sano del caso.

**Validación:** `python modulo2_motor_alertas/backtest.py`. Deja fuera un evento de lluvia, ajusta con los demás y predice el que dejó fuera.

## 2a · API de clima y mapeo a zonas

**Por qué Open-Meteo:**
- da la precipitación horaria en mm/h, igual que el dataset;
- consulta muchos puntos en una sola petición;
- no pide API key.

WeatherAPI y OpenWeatherMap también sirven (ambas con pronóstico horario), pero piden key y registro; Open-Meteo no.

**Cómo se mapea la lluvia a cada zona:**
1. Se consultan los 14 centroides y una malla de 0.04° (52 puntos dentro de los polígonos).
2. Open-Meteo responde con la celda de su grilla; esa **coordenada devuelta** se asigna a su zona con punto en polígono (`shapely`).
3. La lluvia de la zona es el promedio de sus celdas. Si una zona no recibe ninguna celda propia, como Independencia, se usa su centroide.

**Supuesto de hora:** Open-Meteo marca a las 16:00 la lluvia de 15:00–16:00, así que el motor resta 1 h para alinearla con `HOUR`. Si el dataset usara la otra convención, el motor avisaría 1 h antes, que es el error más barato.

## 2b.1 · ¿Qué lluvia dispara la alerta? No es igual en todas las zonas

Evidencia: 322 horas-zona con lluvia ≥ 0.5 mm/h en los 8 eventos **sin bono** de marzo.

| Franja y sensibilidad (P3) | Evidencia | Regla |
|---|---|---|
| Pico (12–14 h y 19–21 h), todas las zonas | Con cualquier lluvia ≥ 0.5 mm/h se satura el 89–100 % | ≥ 0.5 mm/h |
| Valle, sensibilidad Crítica (Santiago, Carretera Nacional) | Con 0.5–2 mm/h, 1 de 10 saturadas; con ≥ 2 mm/h, **12 de 16** | ≥ 0.5 mm/h; con ≥ 2 mm/h, nivel mínimo ALTO (heurística, n = 16) |
| Valle, sensibilidad Alta (vigilancia: Santa Catarina, Apodaca-Huinalá) | 0 de 26 saturadas; ratio ~1.4 con ≥ 2 mm/h | ≥ 2 mm/h |
| Valle, sensibilidad Normal (10 zonas) | **0 de 130** saturadas; ratio ~1.3 | ≥ 5 mm/h (evita pagar de más, P4) |

**Condiciones adicionales:**
- Pedidos proyectados ≥ 3: de madrugada, un ratio alto con 1 o 2 pedidos es ruido.
- Ratio proyectado ≥ **1.5**.

**Niveles:**
- MEDIO: ≥ 1.5.
- ALTO: ≥ 1.8.
- CRÍTICO: ≥ 2.4, el doble del techo sano. Es un nivel de comunicación, no un resultado del modelo.

**Por qué 1.5:** detecta lo mismo que 1.35 (97 %) con 150 alertas en vez de 161, y el 100 % de sus alertas tuvo un ratio real > 1.2. Los parámetros se eligieron con la misma muestra que los evalúa.

**Qué aporta el modelo frente a una regla simple:**
- En hora pico, la regla trivial "alertar si llueve" logra lo mismo que el modelo: precisión 0.96, detección 0.91.
- La regla completa del motor detecta el **99 %**, con precisión 0.93.
- Su aporte está **fuera de pico**: anticipa 12 de 13 saturaciones que la regla trivial no ve.
- Y dice **cuánto pagar**.

## 2b.2 · ¿Con cuánta anticipación actuar?

**Hay dos etapas:**
- **Acción inmediata:** la hora en curso y las 2 siguientes.
- **Pre-alerta:** la hora 3. No gasta: confirma en 60 min.

**El pago rige desde la primera hora en riesgo, no antes.** Ejemplo: "subir de 56 a 97 MXN desde las 12:00 · programar antes de las 11:30". La flota responde al pago **en la misma hora** (P5: el coeficiente de la hora anterior es −0.010). Pagar antes es gasto sin efecto, como los 36,111 MXN pagados en seco que muestra P4.

## 2b.3 · ¿Cuánto subir? De X a Y MXN

```
Δrt        = (1 + Δrt_zona)·(1 + Δrt_tramo)/(1 + Δrt_media) − 1      cambio de flota con lluvia, sin bono
ratio_proy = pedidos_base·(1 + Δped_tramo) / (repartidores_base·(1 + Δrt))
X          = tarifa base de la zona y hora (sin recargo de pico)
Y          = tarifa_base + (ratio_proy·(1+Δrt)/1.2 − 1 − Δrt) / k      pago que deja el ratio en 1.2
Y final    = entre X + 5 y 97 MXN
```

- **Base comparable:** horas secas pagadas a tarifa base (≤ 62 MXN). Con el recargo de pico ninguna hora seca se saturó; compararse con ellas exageraba el efecto de la lluvia.
- **k = 0.0278:** cada MXN sobre la tarifa base suma **2.78 % de la flota base** bajo lluvia. r = 0.92; intervalo de 90 % por evento: 2.44 a 2.99 %. Es estable entre zonas (0.026 a 0.030) y en horas secas (0.030 a 0.031).
- **Por qué llevar a 1.2 y no quedarse corto:** en horas pico con lluvia ≥ 2 mm/h, pagar +5 a +20 MXN dejó el ratio en 1.87 y el 28 % de las horas saturadas (n=43); pagar más de +30 lo dejó en 1.18 con 0 % saturadas (n=45). Un monto "a medias" sigue saturando.
- **El volumen cambia el gasto, no la eficiencia:** cada pedido llevado al rango sano cuesta 65–72 MXN, tenga la zona 16 o 54 pedidos por hora; lo que crece con el volumen es el total (~640 a ~2,230 MXN/h). Con pocos pedidos no se alerta (mínimo 3), y Y nunca busca bajar de 1.2, así que no se paga de más.
- **Tope de 97 MXN:** es el máximo pagado en el histórico. Si Y lo toca, la alerta lo dice e informa el ratio que queda. Ejemplo: Santiago, 56 → 97 MXN, queda en ~1.3.
- **Sesgo declarado:** en las lluvias sin bono se pagaron +2.1 MXN sobre la tarifa base, así que Y puede quedar ~2 MXN corto. Corregirlo no mejora el backtest (error 0.398 frente a 0.391).

**Backtest, dejando un evento fuera (8 eventos, 322 horas-zona):**
- error absoluto medio del ratio: 0.39;
- sesgo: +0.03 en pico y −0.09 en valle;
- **por evento** el error va de 0.18 a 0.69 y el sesgo de −0.41 a +0.62.

**Límite:** el backtest usa la lluvia observada, no la pronosticada, así que no mide el error del pronóstico del clima.

## 2b.4 · ¿Cómo no repetir la alerta del mismo evento?

**Memoria por zona** (`evaluar_deduplicacion`, la misma regla en el motor y en el agente):
- Una alerta no se repite mientras su evento siga activo.
- La ventana de **3 h** se cuenta desde la última vez que se detectó el evento. Así una lluvia larga no reenvía cada 3 h.
- Solo se vuelve a avisar si hay **escalamiento**: sube el nivel, una pre-alerta pasa a acción inmediata o Y sube ≥ 8 MXN.

**Ejemplo:** el 8 de marzo, esta regla deja 42 alertas en 14 zonas (antes 56) y anticipa 42 de las 47 horas-zona saturadas.

Cada decisión queda registrada en `logs/motor_alertas.jsonl`.

## 2c · Salida (`python modulo2_motor_alertas/motor.py --escenario frente_sur`)

```
Zona: Santiago
Precipitación esperada: 7.2 mm/hr en las próximas 2 horas
Riesgo: ALTO (ratio proyectado ~1.7 basado en histórico)
Acción recomendada: subir earnings de 55 a 62 MXN desde las 16:00 (programarlo en los próximos 30 min)
Zonas secundarias a monitorear: Carretera Nacional, Santa Catarina
```
