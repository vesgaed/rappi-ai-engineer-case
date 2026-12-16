# Revisión crítica (abogado del diablo)

**Fecha:** 15 de diciembre de 2026.

**Qué es.** Un revisor independiente leyó el enunciado, el notebook 02, el código de los tres módulos y los logs, sin modificar el repositorio. Recalculó las cifras con scripts propios e intentó refutar cada afirmación.

**Qué contiene.** Cada fila dice:
- qué se cuestionó;
- cómo lo respondimos con la evidencia actual y por qué;
- en qué estado quedó.

**La fuente de verdad es el enunciado del caso.**

**Resultado general.** Las cifras centrales se reprodujeron:
- 513 horas saturadas;
- k = 0.0278, con IC90 de 2.44 a 2.99 %;
- la corrección del efecto de la lluvia, de −37 % a −18 %.

Los ataques posibles se concentran en cuatro frentes:
- cuánto aporta el modelo frente a una regla simple;
- la solidez del nivel "Alta" de sensibilidad;
- el momento de aplicar el pago;
- el Módulo 3, que nunca se había probado con un envío real.

**Estados posibles:**
- **Resuelto:** se cambió código o documento.
- **Respondido:** la evidencia sostiene lo que hacemos; se explica.
- **Documentado:** es una limitación declarada.
- **Decisión del usuario:** requiere tu elección.

## Hallazgos y respuestas

| ID | Qué se cuestionó | Respuesta con la evidencia actual (y por qué) | Estado |
|---|---|---|---|
| C1 (alta) | "El motor detecta 91 % de las saturaciones". Una regla trivial ("alertar si llueve en hora pico") logra lo mismo: 140 alertas, precisión 0.96 y detección 0.91. | **Es cierto en hora pico:** ahí cualquier lluvia ≥ 0.5 mm/h satura (89–100 %).<br>**Medimos la regla completa del motor** en `backtest.py`, con umbral de lluvia por zona y franja y riesgo ≥ MEDIO: 157 alertas, precisión 0.93, **detección 0.99**.<br>**El aporte está fuera de pico:** de 13 saturaciones fuera de hora pico (Santiago y Carretera Nacional), el motor anticipa 12 y la regla trivial ninguna.<br>**El otro aporte es el monto:** cuánto pagar, Y. La regla trivial no lo da.<br>**Cómo lo presentamos:** el modelo no se vende por la detección en pico. | Resuelto (backtest y documento de umbrales) |
| C2 (alta) | El sesgo agregado (+0.03 en pico) oculta sesgos por evento de −0.41 a +0.62. Con 8 eventos, la muestra efectiva es 8. | `backtest.py` ahora imprime el error y el sesgo **por evento**: el error va de 0.18 a 0.69 y el sesgo de −0.41 (5 mar) a +0.62 (25 mar, 12 h). Declaramos n = 8 eventos. | Resuelto y documentado |
| C3 (alta) | P2 dice "más cuanto más llueve". Separado por franja, fuera de pico el efecto es un escalón en 2 mm/h; en pico no es monótono. | **Aceptado en la redacción.** Ahora decimos: fuera de pico, escalón desde ~2 mm/h; en pico satura con cualquier lluvia. Así lo usa el motor: umbrales 0.5 mm/h en pico y 2 o 5 mm/h fuera de pico según la sensibilidad.<br>**Mantenemos los tramos en la proyección:** cambiarlos a franja × (< 2 / ≥ 2) baja el error de 0.391 a 0.377, una mejora menor que no cambia ninguna decisión. Declaramos el n de cada tramo. | Documentado (P2 reescrita en T1.4) |
| C4 (alta) | El nivel "Alta" no es robusto: Santa Catarina y Huinalá frente a Escobedo incluyen 0 en el bootstrap. Además, el texto ("dos saltos más grandes") no coincide con el corte de 0.65. | **Aceptado.** Solo Santiago y Carretera Nacional se separan con claridad del resto. "Alta" queda como **nivel de vigilancia**, no como hallazgo estadístico.<br>Se corrige el texto del corte y se unifica 0.65 en el notebook y la documentación.<br>**Impacto en el motor:** en hora pico el umbral es 0.5 mm/h para todas las zonas, así que el nivel Alta solo cambia el umbral fuera de pico (2 frente a 5 mm/h). | Documentado (T1.4) |
| C5 (alta) | P3 "por qué": la sensibilidad podría explicarse por el **tamaño de la flota base** (Spearman 0.85) y no por relieve y acceso. El "97 %" es casi una identidad contable. | **Aceptado.** Presentamos las dos hipótesis: flota chica, y periferia con relieve y acceso por carretera. Con 14 zonas no se pueden separar.<br>El "97 %" se describe como descomposición (el ratio cae por la oferta, no por la demanda), no como mecanismo causal.<br>Los atributos de relieve vienen de DESCRIPTION y son supuestos del analista. | Documentado (T1.4) |
| C6 (alta) | P5 dice que el pago no tiene efecto rezagado, pero el mensaje mandaba "subir en 30 min" una lluvia que llega en 2 h. | **Resuelto en el motor y en el mensaje:** se decide ya, pero el pago rige **desde la primera hora en riesgo**. Ejemplo: "SUBIR earnings de 56 a 97 MXN desde las 12:00 · programar antes de las 11:30".<br>Si la lluvia ya está en la hora en curso, el mensaje dice "ya". La pre-alerta dice "NO subir aún". | Resuelto |
| C7 (alta) | El 68 % de la saturación es hora pico seca sin recargo y el motor no alerta nada de eso. | **El enunciado del Módulo 2 pide un motor de alertas por clima.** La saturación en seco tiene otra palanca: el recargo de hora pico (P4), y su corrección es de configuración, no de alerta.<br>**Opciones:** (a) declararlo como siguiente paso, con su costo: poner el recargo de +18 MXN en las 977 horas pico sin recargo costaría ~424 k MXN al mes, 7 % del gasto (P4); (b) agregar un aviso diario "zonas sin recargo en pico". | **Decisión del usuario** |
| C8 (media) | "11,003 pedidos en riesgo" se mide sobre 1.2 × repartidores; el 46 % ocurre en horas no saturadas. | Se renombra como **"pedidos por encima de la capacidad sana (1.2)"** y se agrega el dato de pedidos sobre 1.8: 2,101. El mensaje de Telegram ya usa "capacidad sana". | Resuelto en M3; documentos en T1.4 |
| C9 (media) | El umbral 1.35 se eligió en el mismo backtest con el que se evalúa. Con 1.5 la detección es la misma y hay menos alertas. 2.4 no tiene evidencia. | **Se cambió a 1.5:** misma detección (97 %) con 150 alertas en vez de 161, y 100 % con ratio real > 1.2.<br>**2.4 se declara como nivel de comunicación:** el doble del techo sano (2 × 1.2), no un resultado del modelo.<br>Se declara que los parámetros se eligieron dentro de la muestra. | Resuelto y documentado |
| C10 (media) | "Zona Crítica + ≥ 2 mm/h → ALTO" sale de 16 horas-zona. | **Es una heurística y se declara con su n:** 16 horas-zona, 12 saturadas. Corrige un sesgo medido del modelo en esas horas: proyecta 1.48 cuando lo real es 2.13. | Documentado |
| C11 (media) | k se identifica con 3 tormentas con bono; el intervalo es angosto para 3 grupos. Unidades confusas. | **Lo sostienen pruebas independientes:**<br>- k por zona entre 0.026 y 0.030;<br>- pendiente en seco de 0.030 a 0.031;<br>- relación lineal;<br>- el modelo aditivo ajusta mejor que el multiplicativo;<br>- el recargo parece asignado al azar.<br>**Unidades:** siempre "% de la flota base por MXN". `backtest.py` ya lo imprime así. | Documentado |
| C12 (media) | El efecto de la lluvia se midió con +2.1 MXN pagados sobre la tarifa base, así que Y queda ~2 MXN corto. | **Verificado:** +2.09 MXN, y el efecto neto de pago es −22.7 % frente a −16.9 % observado.<br>**Probamos la corrección en el backtest:** el error no mejora (0.398 frente a 0.391). El sesgo en pico empeora (+0.10) y el global mejora (−0.01).<br>Mantenemos el modelo y **declaramos que Y puede quedar ~2 MXN corto**. Explica por qué P5 dice −22 % y P2 −17 %. | Documentado |
| C13 (media) | En la demo, 3 de cada 5 zonas tocan el tope de 97 MXN. | El tope está dentro de lo observado (máximo con lluvia en pico: 96.8 MXN). El mensaje ya muestra "tope histórico, deja ~1.3": quien lo lee sabe que el pago no basta. | Resuelto |
| C14 (media) | Restar 1 h a Open-Meteo puede desalinear si el dataset sigue la misma convención. | Open-Meteo documenta que su valor horario es la lluvia de la hora previa. El dataset no resuelve la ambigüedad: la hora siguiente no muestra efecto. **Se declara como supuesto.** Si fuera al revés, el motor avisa 1 h antes de lo necesario, que es el error más barato. | Documentado |
| C15 (alta) | Solo se mapeaba el centroide pedido, no la coordenada **devuelta** por el API, y el caso dice "debes usar los polígonos". | **Resuelto:**<br>1. Se consultan los 14 centroides más una malla de 0.04° (52 puntos) dentro de los polígonos.<br>2. La coordenada que **devuelve** Open-Meteo se asigna a su zona con punto en polígono.<br>3. La lluvia de la zona es el promedio de sus celdas.<br>**Prueba en vivo:** 13 zonas con celdas propias e Independencia por respaldo de centroide; 1.1 s. | Resuelto |
| C16 (**crítica**) | El guardrail aprobaba "ratio 9.9, subir de 66 a 54 YA, vigilar San Pedro" y "subir YA" en una pre-alerta. | **Resuelto con un rediseño:** el LLM solo redacta dos frases en JSON con esquema, y **el código escribe todas las cifras**.<br>**El guardrail rechaza:**<br>- números que no estén en los datos de la alerta;<br>- otras zonas;<br>- frases vagas;<br>- verbos de gasto en pre-alertas;<br>- exceso de palabras.<br>Hace un reintento con los motivos y, si vuelve a fallar, usa la plantilla. Hay una prueba con los dos mensajes falsos. | Resuelto |
| C17 (**crítica**) | No hay evidencia de un envío real a Telegram con el LLM: todo era `dry_run` y plantilla. | **LLM verificado en real:**<br>- Sonnet 5.5 aprobó el guardrail en 4 de 4 alertas, a $0.0032 por alerta y 1.9 s de mediana;<br>- Haiku 5.5: $0.0002 y 1.6 s;<br>- Opus 5.5: $0.0063 y 2.2 s.<br>**Telegram sigue pendiente:** el token del `.env` no tiene la forma `<número>:<clave>` y falta confirmar el chat de prueba. | **Decisión y acción del usuario** |
| C18 (media) | El costo no se había medido y el mensaje permitía 95 palabras. | **Medido** (ver C17). El mensaje queda en ≤ 60 palabras y se valida con una prueba: 6 líneas y la acción en la línea 4. | Resuelto |
| C19 (media) | En seco, las diferencias entre zonas no son significativas (p ≈ 0.17). | **Aceptado:** "en seco la saturación es de toda la ciudad; con lluvia, de Santiago y Carretera Nacional". | Documentado (T1.4) |
| C20 (baja) | Las 14 horas "saturadas por llovizna" son en realidad pico a tarifa base. | Se reclasifican como pico sin recargo, y el 68 % pasa a ~71 %. | Documentado (T1.4) |
| C21 (baja) | La hora previa a la lluvia muestra +0.13 de Δ repartidores por la campaña del 7 de marzo. | Se excluyen las horas pagadas en esa prueba. La campaña del 7 de marzo (15–17 h, antes de una llovizna de 0.7 mm/h) sirve como **ejemplo real de falso positivo**: se pagó por un pronóstico que casi no llegó. | Documentado (respuesta de Q&A) |
| C22 (media) | El 65 % de la prima del recargo de pico se pagó en horas que habrían quedado entre 1.2 y 1.8. | Se fija un objetivo explícito y único: **llevar el ratio a 1.2**, el techo sano del caso. Es el mismo objetivo en P4 y en el motor (Y apunta a 1.2). | Documentado |
| C23 (media) | `referencia_modelo_corregido.py` ya no corre. | Lo reemplaza `modulo2_motor_alertas/backtest.py`, que usa las funciones vigentes. | Resuelto |
| C24 (baja) | Resumen, informe y README todavía tienen cifras viejas. | Actualizados y verificados en un clon limpio. | Resuelto |

### Segunda ronda (15 dic): diseño de la demo y motor de balance

Dos agentes revisaron `docs/demo/diseno_demo_en_vivo.md`: un contradictor, que verificó con los datos, y un validador de cumplimiento contra el enunciado.

| # | Qué se cuestionó | Cómo se respondió y por qué | Estado |
|---|---|---|---|
| C25 (crítica) | El disparador "desvío observado" no predice: tras un desvío ≤ −15 % de flota, la hora siguiente vuelve a la base (+0.1 %, n=670). Además es reactivo, lo contrario de lo que pide el caso. | Sale del motor evaluado. Vive solo en el simulador, rotulado como "monitoreo · requiere datos en vivo". | Diseño ajustado |
| C26 (crítica) | "El botón de envío real siempre manda un mensaje" es falso: si la memoria suprime todas las zonas, no sale nada. | El botón usa `--sin-memoria`; se agrega una prueba. | Diseño ajustado |
| C27 (alta) | Los choques manuales que persisten hacen que el simulador contradiga los datos (correlación hora a hora −0.01). | Cada choque dura una hora, y el panel lo dice. | Diseño ajustado |
| C28 (alta) | Con ruido independiente por hora, el aprendizaje queda sobreconfiado: el residuo real tiene un efecto por tormenta (≈0.10 en log). | El mundo tiene ruido en dos niveles y se aprende por tormenta. Se agrega un escenario de "mundo mal especificado". | Diseño ajustado |
| C29 (alta) | Δzona y k quedan confundidos si todo se paga. | Δzona se aprende solo de horas con lluvia sin pago; k solo de horas con pago. Nunca se aprende del contrafactual. | Diseño ajustado |
| C30 (alta) | Y con estado observado se queda corto en todo el recargo (~18 MXN), porque los repartidores observados ya responden a la tarifa vigente. | Y parte de la tarifa vigente; mínimo 3 pedidos. | Diseño ajustado |
| C31 (alta) | Los disparadores pueden contradecirse y oscilar: dos SUBIR distintos en la misma hora, o un BAJAR inmediato. | Un solo estado por zona, con prioridades. Se baja con ratio ≤ 1.0 y tras 2 h como mínimo (histéresis). | Diseño ajustado |
| C32 (media) | Las cifras "15 % más pedidos → 100 %" (n=6) y "15 % menos repartidores → 90 %" son débiles o puramente aritméticas. | Se citan con su n. La primera no se usa; la segunda se presenta como aritmética (1.71 ÷ 0.85 ≈ 2.0). | Corregido |
| C33 (media) | En la demo pueden fallar el límite de Telegram, ngrok, el error 409 y el candado del servidor durante la llamada al LLM. | El reloj espera a la cola, con máximo 4 mensajes por ronda. Se usa `ThreadingHTTPServer` y no se toma el candado en I/O. El panel consulta cada 2 s. | Diseño ajustado |
| C34 (media) | Ciudad B gana siempre por construcción. | Se agrega un caso con una Ciudad B distinta, donde el prior estorba, y se explica la arquitectura de escalamiento con su costo. | Diseño ajustado |
| C35 (media, cumplimiento) | Ampliar el Módulo 2 justo antes de la entrega arriesga la salida 2c, la simplicidad y el documento de 1 página. | La salida 2c queda fija por prueba. Al Módulo 2 solo entran los disparadores con datos reales (plan del día y volver a la base). El detalle va en un anexo. **Decisión del usuario (16 dic): el Módulo 2 queda como pide el enunciado; el motor de balance es un adicional del simulador.** | Resuelto |
| C36 (alta, cumplimiento) | Falta el envío real a Telegram con `message_id` en el log, el repositorio remoto, el deck y el simulacro. El simulador no cabe en los 5 min del Módulo 3. | El envío real va primero y por terminal. El simulador, después o en el Q&A. Se agregaron: prueba de 2c, `--limpiar-estado` en el README, limitaciones, comando de los notebooks y ruta relativa en el ETL. **16 dic: primer envío real al grupo de prueba, 4 mensajes con `message_id` 4–7 en el log (3 redactados con Sonnet + 1 consolidado con plantilla).** Falta el push. | En curso |

## Objeciones descartadas tras verificarlas

| ID | Objeción | Por qué se descarta |
|---|---|---|
| D1 | La correlación de la lluvia con Δ ratio está inflada por el recargo. | Limitada a horas a tarifa base sube a 0.53: el 0.41 es conservador. |
| D2 | La demanda depende de la tarifa. | La diferencia de pedidos con y sin recargo por zona va de −0.83 a +0.48: no hay efecto. |
| D3 | El recargo se activa porque ya había saturación (causalidad inversa). | La probabilidad de recargo es 0.55 sin saturación previa y 0.60 con ella: no hay relación. |
| D4 | La respuesta al pago no es lineal o k cambia por zona. | Ver C11. |
| D5 | El backtest usa el dato que intenta predecir. | Las bases salen de horas secas y el evento de prueba se excluye. Solo hay selección de parámetros dentro de la muestra (C9). |
| D6 | El ratio o la saturación no coinciden con el caso. | `ratio = orders / connected_rt` (diferencia máxima 5e-5) y saturación = ratio > 1.8. |
| D7 | Los precios de Claude están mal citados. | Coinciden con la documentación oficial. |

## Las 10 preguntas más duras del panel y la respuesta preparada

**1. "La regla 'llueve en hora pico' da lo mismo que tu motor."**
En hora pico, sí: ahí cualquier lluvia satura. El motor agrega dos cosas que la regla no da:
- anticipa 12 de 13 saturaciones fuera de pico, lo que lleva la detección de 91 a 99 %;
- dice cuánto pagar.

**2. "Tu P5 dice que no hay efecto rezagado. ¿Por qué pagar antes?"**
No pagamos antes. Se decide antes y el pago rige desde la hora de la lluvia; el mensaje lo dice textualmente.

**3. "Dos tercios de la saturación son en seco. ¿Por qué no alertas eso?"**
Depende de la decisión C7. Respuesta base: es un problema de configuración del recargo de hora pico (P4), no de alerta temprana. Es el siguiente paso, con su costo.

**4. "¿Montaña o flota chica?"**
Con 14 zonas no se separan. Damos las dos hipótesis y el dato que las distinguiría: el comportamiento de una zona chica en valle con lluvia, medido con más ciudades.

**5. "¿Santa Catarina y Huinalá son distintas de Escobedo?"**
No con significancia. Por eso "Alta" es un nivel de vigilancia, y en hora pico no cambia nada.

**6. "k sale de 3 tormentas con bono."**
Lo respaldan la pendiente en seco (0.030), la estabilidad por zona, la linealidad y la asignación al azar del recargo.

**7. "¿Por qué 1.5? ¿De dónde sale 2.4?"**
1.5 tiene la misma detección que 1.35 con menos alertas. 2.4 es el doble del techo sano, un nivel de comunicación.

**8. "¿Por qué restar 1 h a Open-Meteo?"**
Por la convención documentada de Open-Meteo. Si fuera al revés, avisamos 1 h antes, que es el error barato.

**9. "¿Qué pasa si el LLM escribe 'de 66 a 54'?"**
No puede: el LLM no escribe cifras de acción, el código sí. Si inventa un número en sus frases, el guardrail lo rechaza. Se muestra en vivo con la prueba.

**10. "¿Cuántas falsas alarmas al mes y cuánto cuestan?"**
- Con lluvia observada: 0 alertas sin problema real el 8 y el 25 de marzo (ratio real ≤ 1.2).
- La falsa alarma real viene del error del pronóstico del clima. Ejemplo: la campaña del 7 de marzo.
- Mitigaciones: pre-alerta sin gasto a 3 h, confirmación a 1 h y pago solo desde la hora de lluvia.
