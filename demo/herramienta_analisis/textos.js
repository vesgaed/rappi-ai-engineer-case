/* Contenido de las pestañas P1–P5, Glosario, y Proceso.
   Las cifras salen de modulo1_diagnostico/02_diagnostico_p1_p5.ipynb y del backtest del motor. */

const PREGUNTAS = [
  {p: "P1", titulo: "¿En qué horas y zonas la operación alcanza niveles críticos de saturación? Cuantifica.",
   resp: "Solo en almuerzo (12–14 h) y cena (19–21 h). Dos de cada tres horas saturadas fueron picos sin lluvia pagados a tarifa base.",
   cifras: [["513", "horas-zona saturadas (5.1 %)"], ["13,657", "pedidos en esas horas (14.4 % del mes)"], ["11,003", "pedidos en riesgo"], ["348 (68 %)", "pico seco a tarifa base"], ["0", "pico seco con recargo"], ["21 % → 69 %", "almuerzo: seco → lluvia"]],
   puntos: ["Sin lluvia lideran San Nicolás (22 % de sus horas pico), Guadalupe (21 %) y Mitras Centro (19 %): las zonas de más volumen.",
     "Con lluvia en pico lideran Carretera Nacional (68 %) y Santiago (58 %).",
     "Fuera de pico casi no hay saturación: 13 horas-zona en el mes, todas con lluvia.",
     "Se mide con tres lentes a la vez: frecuencia (% de horas), intensidad (ratio) y volumen (pedidos en riesgo), para no darle el mismo peso a una hora con 3 pedidos que a una con 40."],
   casos: ["pico-base"], noAfirmar: "Que la lluvia es la principal causa de saturación del mes: en horas es el 29 %; la falta de recargo en pico pesa más."},
  {p: "P2", titulo: "¿Qué variable externa se correlaciona con el deterioro del ratio? Describe el mecanismo.",
   resp: "La precipitación. Actúa en tijera: sube la demanda y baja la oferta al mismo tiempo, desde 0.5 mm/h.",
   cifras: [["+0.41", "correlación con Δ ratio (vs. misma zona y hora en seco)"], ["+13 a +27 %", "pedidos según intensidad"], ["−9 a −25 %", "repartidores según intensidad"], ["1.74 → 2.65", "ratio en pico, sin bono"], ["96 %", "horas pico saturadas con lluvia sin bono"], ["−18 %", "flota en pico (no −37 %)"]],
   puntos: ["Fuera de pico la misma lluvia lleva el ratio de 0.77 a 1.20 y satura solo el 7 %: la hora decide el impacto.",
     "La hora antes y después de la lluvia no muestran efecto (Δ ratio −0.08 y −0.03): el efecto es inmediato.",
     "Corrección de rigor: contra una base que mezcla horas con y sin recargo, la caída de repartidores parecía −37 %. Contra horas secas a tarifa base es −18 %. La otra mitad era la falta de recargo, no la lluvia.",
     "La correlación simple (+0.32) subestima porque mezcla horas y se diluye con los bonos."],
   casos: ["tijera", "tormenta"], noAfirmar: "Que la lluvia quita 37 % de los repartidores: ese número tenía mezclada la tarifa."},
  {p: "P3", titulo: "¿Todas las zonas responden igual? ¿Cuáles son más vulnerables y por qué?",
   resp: "No. Santiago y Carretera Nacional son críticas; Santa Catarina y Apodaca Huinalá, altas. La diferencia está en cuántos repartidores se desconectan, no en la demanda.",
   cifras: [["−40 %", "flota de Santiago con lluvia"], ["−30 %", "Carretera Nacional"], ["−10 %", "Centro"], ["r = −0.99", "Δ flota vs. Δ ratio entre zonas"], ["97 %", "de la diferencia entre zonas la explica la oferta"], ["+16 a +27 %", "pedidos: parecido en todas"]],
   puntos: ["Intervalos de 90 % remuestreando eventos completos: Santiago +0.61 a +1.91 en Δ ratio. Su límite inferior supera el valor central de todas las zonas normales.",
     "La descripción oficial dice que Santiago es zona de montaña con acceso solo por carretera y que Carretera Nacional es un corredor abierto. Santiago además opera con 4–8 repartidores.",
     "Que la pendiente y la carretera causen la desconexión es una hipótesis coherente con los datos; se valida con telemetría GPS.",
     "La corrección del recargo cambió las magnitudes (Santiago antes −46 %), no el ranking."],
   casos: ["zonas"], noAfirmar: "Que está demostrado que el terreno causa la desconexión: es una hipótesis."},
  {p: "P4", titulo: "¿El nivel de earnings está bien calibrado? ¿Hay gasto ineficiente? Días exactos.",
   resp: "No. Se pagó de más sin riesgo y faltó pago con riesgo. La falla más grande es la hora pico pagada a tarifa base, casi todos los días.",
   cifras: [["36,111 MXN", "prima sin riesgo: 3, 7, 14 y 22 mar"], ["147 h", "saturadas en tormentas sin bono: 5, 8, 25 y 28 mar"], ["348 h", "saturadas en pico seco sin recargo"], ["7.2 %", "del gasto mensual costaría poner el recargo en esas horas"], ["9 %", "de ese costo cubre el gasto ineficiente"], ["~60 MXN", "por pedido en riesgo evitado"]],
   puntos: ["Un pago se juzga por el riesgo que había antes de pagar, no por el ratio que quedó: un bono que funciona deja el ratio bajo justamente porque evitó la saturación (12 mar 20 h: 93 MXN, ratio 1.18).",
     "Monto fijo que no sigue la hora: 15 mar, 72 MXN de 10 a 14 h, no alcanzó al entrar al almuerzo (ratio 0.93 → 1.59). 12 mar, 93 MXN a las 22 h, ya fuera de pico, sobró.",
     "El calendario no explica nada: quincenas y fin de semana tienen ratio y prima parecidos.",
     "Lo del recargo es observacional; que en la misma fecha-hora unas zonas lo tuvieran y otras no lo acerca a un experimento natural."],
   casos: ["ineficiente", "pico-base", "fijo"], noAfirmar: "Que con mover el gasto ineficiente se paga el recargo: cubre el 9 %."},
  {p: "P5", titulo: "¿Qué relación hay entre earnings y saturación? ¿Es simple?",
   resp: "Pagar más atrae repartidores y baja la saturación, pero no es simple: depende de la lluvia, la hora y la zona, y dura solo mientras se paga.",
   cifras: [["+0.10", "correlación bruta (engaña)"], ["−0.71", "correlación controlada con el ratio (lluvia)"], ["+2.78 %", "repartidores por MXN extra"], ["2.44–2.99 %", "IC 90 % por evento"], ["−0.010", "efecto de la hora anterior"], ["97 MXN", "tope: máximo pagado"]],
   puntos: ["La correlación bruta es casi cero porque el pago se sube cuando ya hay riesgo (causalidad inversa). Comparando misma zona, hora y tipo de día aparece la relación real.",
     "Tormentas parecidas: con 73–93 MXN saturaron 0–4 % de las horas; sin bono, 30–88 %.",
     "En pico seco, +18 MXN suman 7.8 repartidores en esa misma hora (ratio 1.73 → 1.11) y se pierden en la siguiente si baja el pago.",
     "Por eso el motor actúa 1–2 h antes y a 3 h solo avisa: pagar antes es gasto sin efecto."],
   casos: ["dosis", "tormenta"], noAfirmar: "Que la elasticidad es causal y exacta: es una asociación controlada con intervalo."},
];

const G = (cat, t, d, ej, pq) => ({cat, t, d, ej, pq});
const GLOSARIO = [
  // Negocio y operación
  G("Negocio y operación", "Ratio operacional", "Pedidos divididos entre repartidores conectados en una zona y hora. Es la métrica central del caso.", "Santiago a las 13 h con 8 mm/h: ~12 pedidos para ~3 repartidores → ratio ~3.9."),
  G("Negocio y operación", "Saturación", "Ratio mayor que 1.8: demasiados pedidos para la flota. Clientes esperan, se pierden pedidos y cae el NPS.", "513 horas-zona del mes superaron 1.8."),
  G("Negocio y operación", "Sobre-oferta", "Ratio menor que 0.5: repartidores conectados con pocos pedidos. Es costo sin retorno.", "Los días 3, 7, 14 y 22 de marzo se pagaron ~85 MXN fuera de pico y el ratio quedó en ~0.4."),
  G("Negocio y operación", "Rango saludable", "Ratio entre 0.9 y 1.2. El motor usa 1.2 como objetivo al calcular cuánto subir el pago.", "Y se calcula para que el ratio esperado vuelva a 1.2."),
  G("Negocio y operación", "Repartidores conectados (CONNECTED_RT)", "Repartidores activos en la app en esa zona y hora. Es la oferta disponible.", "Santiago tiene 4–8 en seco; Centro, más de 20 en pico."),
  G("Negocio y operación", "Earnings", "Pago por pedido al repartidor, en MXN. Es la palanca que controla Operations.", "Rango del mes: 45–97 MXN."),
  G("Negocio y operación", "Tarifa base y recargo de hora pico", "En pico seco conviven dos tarifas: ~54.5 MXN (base) y ~72.6 MXN (con recargo). No hay ningún pago entre 60 y 65 MXN.", "Con recargo, 0 de 1,235 horas pico secas se saturaron; a tarifa base, 36 %."),
  G("Negocio y operación", "Bono, prima o incentivo", "Lo que se paga por encima de la tarifa base. En el caso: extra = earnings − tarifa base.", "Tormenta del 12 de marzo: ~93 MXN, unos 39 MXN de prima."),
  G("Negocio y operación", "Hora pico y valle", "Pico: horas cuyo ratio agregado en seco supera 1.2 (12–14 y 19–21 h). El resto es valle.", "La misma lluvia satura 96 % de las horas pico y 7 % de las de valle."),
  G("Negocio y operación", "Pedidos en riesgo", "Pedidos por encima de la capacidad saludable: max(0, pedidos − 1.2 × repartidores).", "11,003 en el mes; 7,068 en pico seco a tarifa base."),
  G("Negocio y operación", "Déficit de repartidores", "Cuántos repartidores faltan para volver a 1.2: max(0, pedidos ÷ 1.2 − repartidores).", "Una hora con 30 pedidos y 12 repartidores tiene déficit de 13."),
  G("Negocio y operación", "Alerta accionable", "Un mensaje que dice qué hacer, dónde, cuánto y para cuándo, no solo que hay riesgo.", "“SUBIR earnings de 56 a 97 MXN en Santiago antes de las 11:30”."),
  G("Negocio y operación", "Fatiga de alertas (alert fatigue)", "Cuando llegan tantas alertas que el equipo deja de leerlas. Se combate filtrando, agrupando y no repitiendo.", "El agente manda máximo 3 alertas individuales y un consolidado, y no repite una zona en 3 h salvo que el riesgo suba."),
  G("Negocio y operación", "Pre-alerta y alerta de acción", "A 3 h el pronóstico es menos seguro y pagar antes no sirve: se avisa sin gastar. A 1–2 h se recomienda actuar.", "P5 mostró que el efecto del pago no dura a la hora siguiente."),
  G("Negocio y operación", "NPS", "Net Promoter Score: mide la recomendación del cliente. La saturación lo baja por esperas y cancelaciones.", "Es el costo de negocio de una hora saturada."),

  // Métricas y estadística
  G("Estadística y analítica", "Ratio agregado vs. ratio promedio", "Agregado = Σ pedidos ÷ Σ repartidores (mide la presión real del bloque). Promedio = media de los ratios de cada fila (da igual peso a una hora con 2 pedidos que a una con 50).", "Almuerzo en seco: promedio 1.46, agregado 1.38."),
  G("Estadística y analítica", "Media y mediana", "La media se mueve con valores extremos; la mediana no. Se usa mediana para la tarifa base porque el pago tiene colas.", "Tarifa base = mediana de earnings en horas secas a tarifa base."),
  G("Estadística y analítica", "Distribución bimodal", "Una distribución con dos picos. Indica que se mezclan dos grupos distintos.", "Earnings en pico seco: un grupo en 50–60 MXN y otro en 65–80. Ese hallazgo destapó la variable confusora del recargo."),
  G("Estadística y analítica", "Correlación de Pearson (r)", "Mide cuánto se mueven juntas dos variables, de −1 a 1. No dice nada de causa.", "Earnings vs. ratio: +0.10 bruta, −0.71 controlando zona, hora y tipo de día."),
  G("Estadística y analítica", "Coeficiente de determinación (r²)", "Proporción de la variación explicada por la relación lineal. Es r al cuadrado.", "Entre zonas, r = −0.99 → la oferta explica ~97 % de la diferencia en Δ ratio."),
  G("Estadística y analítica", "Correlación no implica causalidad", "Dos variables pueden moverse juntas por una tercera o porque una causa la otra al revés.", "Pagar más coincide con más saturación porque se paga cuando ya hay riesgo."),
  G("Estadística y analítica", "Intervalo de confianza (IC)", "Rango de valores plausibles para una estimación, dado el tamaño y la variabilidad de la muestra.", "Elasticidad: 2.78 % por MXN, IC 90 % 2.44–2.99 %."),
  G("Estadística y analítica", "Bootstrap", "Estimar la incertidumbre remuestreando los datos con reemplazo muchas veces y recalculando.", "2,000 remuestreos para el IC de cada zona."),
  G("Estadística y analítica", "Bootstrap por bloques o por evento", "Remuestrear grupos completos (aquí, tormentas) en vez de filas sueltas, porque las horas de una misma tormenta no son independientes.", "Por filas, el IC de la elasticidad salía 2.72–2.96 %: demasiado estrecho. Por evento: 2.44–2.99 %."),
  G("Estadística y analítica", "Independencia de observaciones", "Supuesto de muchos métodos: cada dato no depende de los otros. Se viola en series de tiempo y en datos agrupados.", "Las 14 zonas viven la misma lluvia a la misma hora: no son 14 experimentos independientes."),
  G("Estadística y analítica", "Tamaño de muestra", "Con pocas observaciones, las estimaciones son inestables y los intervalos anchos.", "11 lluvias en el mes, solo 3 con bono. Por eso se estiman efectos de zona y de tramo por separado y no 70 celdas zona × tramo."),
  G("Estadística y analítica", "Regresión lineal (mínimos cuadrados)", "Ajusta la recta que minimiza el error cuadrático entre lo observado y lo predicho.", "Δ repartidores = −0.22 + 0.0278 × MXN extra."),
  G("Estadística y analítica", "Pendiente e intercepto", "Pendiente: cuánto cambia Y por cada unidad de X. Intercepto: Y cuando X = 0.", "Pendiente 2.78 % por MXN; intercepto −22 %: lo que quita la lluvia sin pago extra."),
  G("Estadística y analítica", "Elasticidad (semi-elasticidad)", "Cambio porcentual de una variable ante un cambio unitario de otra. Técnicamente aquí es semi-elasticidad (% por MXN).", "Cada MXN sobre la tarifa base suma 2.78 % de repartidores con lluvia."),
  G("Estadística y analítica", "Control por grupo (residuos)", "Restar a cada observación la media de su grupo para comparar solo dentro del grupo.", "Earnings y ratio se comparan contra la media de su misma zona, hora y tipo de día."),
  G("Estadística y analítica", "Paradoja de Simpson", "Una relación que aparece en el total y se invierte o desaparece al separar por grupos.", "Pago y ratio: +0.10 en total, −0.71 dentro de cada zona-hora."),
  G("Estadística y analítica", "Percentil o cuantil", "Valor bajo el cual cae cierto porcentaje de los datos.", "El IC de 90 % va del percentil 5 al 95 de los 2,000 remuestreos."),
  G("Estadística y analítica", "Valor atípico (outlier)", "Observación muy alejada del resto. Puede ser error o señal.", "Los saltos de repartidores a las 00, 07 y 23 h son artefactos del dataset (cambios de turno)."),
  G("Estadística y analítica", "Análisis exploratorio (EDA)", "Mirar distribuciones, cruces y anomalías antes de modelar.", "La curva horaria en seco y el histograma de earnings en pico."),

  // Inferencia causal
  G("Inferencia causal", "Variable confusora", "Variable que influye a la vez en la supuesta causa y en el efecto, y crea una relación engañosa.", "Tres controladas: hora del día, bonos en tormenta y recargo de pico. Sin el recargo, la lluvia parecía quitar 37 % de la flota; con él, 18 %."),
  G("Inferencia causal", "Contrafactual y base comparable", "Lo que habría pasado sin el factor estudiado. Se aproxima con una base comparable.", "Contra qué se mide la lluvia: la misma zona y hora en seco, pagada a tarifa base."),
  G("Inferencia causal", "Causalidad inversa", "Cuando el efecto provoca la supuesta causa.", "La saturación provoca que se suba el pago, no al revés: por eso la correlación bruta es +0.10."),
  G("Inferencia causal", "Endogeneidad o simultaneidad", "La variable explicativa depende del resultado o se decide al mismo tiempo.", "El bono se activa en las tormentas: el efecto puro de la lluvia se mide en las 8 sin bono."),
  G("Inferencia causal", "Experimento natural", "Situación no diseñada en la que algo varía casi al azar entre grupos comparables.", "En la misma fecha y hora pico unas zonas tuvieron recargo y otras no."),
  G("Inferencia causal", "Prueba A/B", "Experimento controlado: dos grupos aleatorios, uno recibe el cambio.", "Siguiente paso: activar el recargo en pico en zonas elegidas al azar durante 2 semanas y medir saturación."),
  G("Inferencia causal", "Efecto heterogéneo", "El mismo tratamiento produce efectos distintos según el grupo.", "La lluvia quita 40 % de flota en Santiago y 10 % en Centro."),
  G("Inferencia causal", "Sesgo de selección", "Cuando los casos observados no representan a la población por cómo fueron elegidos.", "Juzgar los bonos solo por el ratio final premia los bonos inútiles en seco y castiga los que funcionaron."),

  // Machine learning y modelado
  G("Modelado y machine learning", "Modelo de reglas vs. machine learning", "Reglas explícitas calibradas con datos frente a un algoritmo que aprende la función. Con pocos eventos y necesidad de explicar cada acción, las reglas ganan.", "11 lluvias no alcanzan para entrenar un modelo fiable; las reglas se auditan línea por línea."),
  G("Modelado y machine learning", "Variable explicativa (feature) y objetivo (target)", "Features: lo que el modelo recibe. Target: lo que predice.", "Features: zona, hora, tipo de día, mm/h. Target: ratio esperado."),
  G("Modelado y machine learning", "Línea base (baseline)", "Modelo más simple con el que se compara uno nuevo. Si no lo supera, no vale la complejidad.", "El motor anterior (base mezclada, efectos zona × tramo) es la línea base del modelo corregido."),
  G("Modelado y machine learning", "Sobreajuste (overfitting)", "El modelo memoriza ruido de los datos de entrenamiento y falla en datos nuevos.", "Una tabla zona × tramo con 4–9 horas por celda sobreajusta; por eso se separan efectos de zona y de tramo."),
  G("Modelado y machine learning", "Validación dejando un grupo fuera", "Entrenar con todos los grupos menos uno, probar en ese, y repetir para cada grupo.", "Se deja fuera una tormenta completa cada vez: 8 pruebas sobre tormentas que el modelo no vio."),
  G("Modelado y machine learning", "Fuga de datos (data leakage)", "Usar información en el entrenamiento que no estaría disponible al predecir, o que contamina la prueba.", "Las 3 tormentas con bono participan en la elasticidad; por eso su error (0.12) no es una validación independiente."),
  G("Modelado y machine learning", "Backtest", "Aplicar el modelo al pasado como si fuera en vivo y comparar con lo ocurrido.", "Error medio 0.40 en ratio; detecta 97 % de las saturaciones con umbral 1.5."),
  G("Modelado y machine learning", "Error absoluto medio (MAE)", "Promedio de |predicho − real|. Se lee en las unidades de la variable.", "MAE 0.40 en ratio: el modelo se equivoca en promedio 0.4 puntos de ratio."),
  G("Modelado y machine learning", "Sesgo de un modelo", "Error sistemático en una dirección: promedio de (predicho − real).", "El modelo anterior subestimaba en pico (−0.29); el corregido, +0.03."),
  G("Modelado y machine learning", "Matriz de confusión", "Cruce entre lo que el modelo predijo (alerta / no alerta) y lo que pasó (saturó / no saturó).", "Verdadero positivo: alertó y saturó. Falso positivo: alertó y no saturó."),
  G("Modelado y machine learning", "Precisión", "De las alertas emitidas, qué fracción fue correcta. Baja precisión = falsos positivos = gasto y fatiga.", "Con umbral 1.5, el 100 % de las alertas tuvo ratio real mayor que 1.2."),
  G("Modelado y machine learning", "Exhaustividad (recall)", "De los casos reales, qué fracción detectó el modelo. Bajo recall = saturaciones sin aviso.", "Con umbral 1.5 se detecta el 97 % de las saturaciones."),
  G("Modelado y machine learning", "Umbral de decisión", "El corte que convierte una predicción continua en una acción. Moverlo cambia precisión y recall en sentidos opuestos.", "1.2: 208 alertas y 99 % de recall; 1.8: 140 alertas y 91 %. Se eligió 1.5: detecta lo mismo que 1.35 (97 %) con 150 alertas en vez de 161."),
  G("Modelado y machine learning", "Falso positivo y falso negativo", "FP: alerta sin problema real (cuesta dinero y atención). FN: problema sin alerta (cuesta pedidos y NPS).", "Una llovizna de 0.3 mm/h que no satura sería un FP si disparara: por eso el umbral es 0.5 mm/h."),
  G("Modelado y machine learning", "Extrapolación", "Predecir fuera del rango de los datos usados para calibrar. Muy riesgoso.", "Y nunca supera 97 MXN, el máximo pagado; más allá no sabemos cómo responde la flota."),
  G("Modelado y machine learning", "Efectos aditivos o multiplicativos", "Descomponer un efecto en partes que se combinan, en vez de estimar cada combinación por separado.", "Δ flota = efecto de la zona × efecto de la intensidad ÷ promedio."),
  G("Modelado y machine learning", "Horizonte de pronóstico", "Cuánto adelante se predice. A mayor horizonte, más incertidumbre.", "El motor evalúa 0–3 h: actúa a 0–2 h y avisa a 3 h."),
  G("Modelado y machine learning", "Deriva de datos (drift)", "Los datos cambian con el tiempo y el modelo pierde validez.", "Si Rappi cambia su tarifa base, hay que recalibrar X y la elasticidad."),
  G("Modelado y machine learning", "Recalibración", "Volver a estimar los parámetros con datos nuevos.", "Cada ciudad tendría sus propias tablas puente; el código no cambia."),

  // Ingeniería de datos
  G("Ingeniería de datos", "ETL", "Extraer, transformar y cargar: llevar datos crudos a un formato limpio y documentado.", "Excel de 3 hojas → CSV crudos → CSV procesados con columnas derivadas."),
  G("Ingeniería de datos", "Calidad y auditoría de datos", "Controles de nulos, duplicados, rangos, tipos y consistencia antes de analizar.", "Se detectaron 2 polígonos truncados a 32,767 caracteres (límite de celda de Excel) y se repararon."),
  G("Ingeniería de datos", "Granularidad", "Nivel de detalle de cada fila.", "Una fila = una zona en una hora de un día: 14 × 24 × 30 = 10,080 filas."),
  G("Ingeniería de datos", "Datos sintéticos", "Datos generados por simulación, no observados. Pueden tener artefactos.", "La lluvia es igual en las 14 zonas a la misma hora; en la realidad no."),
  G("Ingeniería de datos", "WKT y polígonos", "Well-Known Text: formato de texto para geometrías.", "POLYGON ((-100.20 25.74, …)) define cada zona."),
  G("Ingeniería de datos", "Punto en polígono", "Determinar si una coordenada cae dentro de una zona.", "Asignar cada punto de pronóstico a su zona."),
  G("Ingeniería de datos", "Centroide", "Punto central de un polígono. Se usa para consultar el clima de la zona.", "Open-Meteo se consulta con los 14 centroides en una sola petición."),
  G("Ingeniería de datos", "API REST y JSON", "Servicio web al que se le piden datos por HTTP; responde en JSON.", "Open-Meteo devuelve precipitación horaria; Telegram recibe mensajes por su Bot API."),
  G("Ingeniería de datos", "Convención de marca de tiempo", "Qué periodo representa cada hora de una serie.", "En Open-Meteo, la precipitación de las 16:00 es la suma de 15:00 a 16:00. Hay que restar una hora para cruzarla con el dataset."),
  G("Ingeniería de datos", "Tabla puente", "Salida de un módulo que otro consume como parámetros.", "Las 4 tablas de data/insights/ conectan el diagnóstico con el motor."),
  G("Ingeniería de datos", "Límite de uso (rate limit)", "Máximo de peticiones permitidas por una API en un periodo.", "Open-Meteo gratuito: uso no comercial con límite diario; en producción haría falta licencia."),

  // Ingeniería de software
  G("Ingeniería de software", "Modularidad y separación de responsabilidades", "Cada módulo hace una cosa y la expone con una interfaz clara.", "clima.py consulta el pronóstico, reglas.py decide, el agente redacta y envía."),
  G("Ingeniería de software", "Una sola fuente de verdad (DRY)", "No repetir la misma lógica en dos lugares: si cambia, cambia en uno.", "metricas.py define ratio, umbrales y base comparable para el notebook y el motor."),
  G("Ingeniería de software", "Pruebas unitarias (pytest)", "Código que verifica automáticamente que otra parte del código hace lo esperado.", "Una prueba confirma que el guardrail rechaza un mensaje con cifras inventadas."),
  G("Ingeniería de software", "Prueba de regresión", "Prueba que asegura que un error corregido no vuelva.", "Una prueba fija que la lluvia de las 16:00 de Open-Meteo se evalúa como hora 15."),
  G("Ingeniería de software", "Reproducibilidad", "Que otra persona obtenga los mismos resultados con el mismo código y datos.", "requirements.txt fijo, semilla 42 en el bootstrap, notebook que corre de principio a fin."),
  G("Ingeniería de software", "Configuración por entorno y secretos", "Las claves y parámetros van en variables de entorno (.env), nunca en el código ni en git.", ".env.example con valores ficticios; .env real ignorado por git."),
  G("Ingeniería de software", "Tolerancia a fallos y degradación elegante", "Si un componente falla, el sistema sigue con una versión reducida.", "Si la API de Claude falla o responde mal, el agente envía la alerta con plantilla."),
  G("Ingeniería de software", "Idempotencia y deduplicación", "Ejecutar dos veces lo mismo no debe duplicar efectos.", "Correr el agente dos veces seguidas no reenvía la misma alerta."),
  G("Ingeniería de software", "Observabilidad y logs estructurados", "Registrar eventos en un formato que se pueda consultar (JSON por línea).", "logs/agente_telegram.jsonl guarda proveedor, latencia, tokens, motivo de rechazo y message_id."),
  G("Ingeniería de software", "Ejecución en seco (dry-run)", "Correr todo el flujo sin efectos externos.", "--dry-run arma los mensajes sin enviarlos a Telegram."),
  G("Ingeniería de software", "Control de versiones", "Historial de cambios con git: quién cambió qué y por qué.", "Un commit por corrección, con el motivo en el mensaje."),
  G("Ingeniería de software", "Programación periódica (scheduler)", "Ejecutar un proceso cada cierto tiempo: cron, Programador de tareas o un bucle.", "El monitoreo corre cada 30 minutos."),
  G("Ingeniería de software", "Escalabilidad", "Capacidad de crecer en volumen (zonas, ciudades) sin rehacer el sistema.", "Para otra ciudad cambian los polígonos y las tablas puente, no el código."),
  G("Ingeniería de software", "KISS y YAGNI", "Mantenlo simple; no construyas lo que aún no necesitas.", "Sin colas ni bases de datos mientras un JSON y un bucle alcancen."),
  G("Ingeniería de software", "Deuda técnica", "Atajos que hoy ahorran tiempo y mañana cuestan mantenimiento.", "La deduplicación estaba escrita dos veces; se unificó."),

  // LLM y agentes
  G("LLM y agentes", "LLM (modelo de lenguaje grande)", "Modelo entrenado con mucho texto que genera lenguaje. Aquí: Claude, vía la API de Anthropic.", "Redacta las dos frases de contexto de cada alerta."),
  G("LLM y agentes", "Prompt y prompt de sistema", "Instrucciones que recibe el modelo. El de sistema fija el rol y las reglas.", "“Eres analista de Operations; escribe en español, máximo 22 palabras, sin cifras nuevas”."),
  G("LLM y agentes", "Salida estructurada (JSON)", "Pedir al modelo campos definidos en lugar de texto libre, para validarlos.", "El modelo devuelve {que_esperar, por_que_actuar}; el código arma el mensaje."),
  G("LLM y agentes", "Alucinación", "El modelo afirma algo falso con seguridad.", "Inventar “ratio 9.9” o invertir X e Y. Por eso el código escribe todas las cifras."),
  G("LLM y agentes", "Guardrail", "Validación automática de lo que produce el modelo antes de usarlo.", "Rechaza números que no estén en los datos de la alerta, nombres de otras zonas y verbos de gasto en pre-alertas."),
  G("LLM y agentes", "Respaldo (fallback)", "Camino alternativo cuando el LLM falla o es rechazado.", "Plantilla determinista con las mismas cifras."),
  G("LLM y agentes", "Temperatura", "Controla la variabilidad de la respuesta. Baja = más predecible.", "Se usa baja: no queremos creatividad en una alerta operativa."),
  G("LLM y agentes", "Tokens, costo y latencia", "Las APIs cobran por tokens de entrada y salida; la latencia es el tiempo de respuesta.", "Cada alerta usa pocos cientos de tokens; el log registra tokens y milisegundos para calcular el costo real."),
  G("LLM y agentes", "Agente vs. pipeline determinista", "Un agente decide pasos; un pipeline sigue pasos fijos. Aquí las decisiones de negocio son deterministas y el LLM solo redacta.", "Quién decide si alertar y cuánto pagar: el código. El LLM solo explica."),
  G("LLM y agentes", "Humano en el ciclo (human-in-the-loop)", "Una persona aprueba o ejecuta la acción que propone el sistema.", "Operations recibe la recomendación y decide subir el pago."),
];

const PROCESO_HTML = `
<div class="tarjeta">
  <h2>Arquitectura en una línea</h2>
  <p class="sub">Tres módulos, una cadena de evidencia: cada regla del motor sale de un hallazgo del diagnóstico.</p>
  <div class="flujo">
    <div class="caja ext"><b>Excel del caso</b>RAW_DATA, ZONE_INFO, ZONE_POLYGONS</div><span class="flecha">→</span>
    <div class="caja m1"><b>ETL</b>src/etl.py · controles de calidad · polígonos reparados</div><span class="flecha">→</span>
    <div class="caja m1"><b>Diagnóstico P1–P5</b>notebook + metricas.py · 6 figuras</div><span class="flecha">→</span>
    <div class="caja m1"><b>Tablas puente</b>data/insights/*.csv</div><span class="flecha">→</span>
    <div class="caja m2"><b>Motor</b>Open-Meteo → proyección → nivel → X → Y</div><span class="flecha">→</span>
    <div class="caja m3"><b>Agente</b>Claude redacta · guardrail · plantilla de respaldo</div><span class="flecha">→</span>
    <div class="caja ext"><b>Telegram</b>alertas + consolidado · memoria anti-repetición · logs</div>
  </div>
  <div class="leyenda"><span><i style="background:var(--azul)"></i>Módulo 1 · 25 %</span><span><i style="background:var(--naranja)"></i>Módulo 2 · 35 %</span><span><i style="background:var(--aqua)"></i>Módulo 3 · 40 %</span></div>
</div>

<div class="dos">
<div class="tarjeta">
  <h2>Proceso seguido</h2>
  <div class="linea-tiempo">
    <div class="etapa"><h3>1. Entender el problema y los entregables</h3><p>Métrica central, cinco preguntas, entregables y pesos. Prioridad del caso: un Módulo 1 sólido vale más que tres superficiales.</p><p class="art">case_documentation/</p></div>
    <div class="etapa"><h3>2. Ingesta y auditoría</h3><p>Lectura del Excel, controles de nulos, duplicados y rangos; reparación de 2 polígonos truncados por el límite de 32,767 caracteres de Excel.</p><p class="art">01_proceso_etl.ipynb · src/etl.py · data/processed/</p></div>
    <div class="etapa"><h3>3. Contexto y exploración</h3><p>Curva de un día seco, efecto del calendario, eventos de lluvia, distribución del pago. Aquí apareció la distribución bimodal del pago en pico.</p></div>
    <div class="etapa"><h3>4. Control de confusoras</h3><p>Hora del día, bonos en tormenta y recargo de pico. Este último cambió la magnitud del efecto de la lluvia de −37 % a −18 %.</p></div>
    <div class="etapa"><h3>5. Respuestas P1–P5</h3><p>Cada respuesta con cifra, gráfico, método, límite y la regla que hereda el motor.</p><p class="art">02_diagnostico_p1_p5.ipynb · resumen_hallazgos.pdf</p></div>
    <div class="etapa"><h3>6. Motor de alertas</h3><p>Pronóstico por zona, proyección del ratio, nivel de riesgo y pago recomendado; validado dejando una tormenta fuera cada vez.</p><p class="art">modulo2_motor_alertas/ · justificacion_umbrales.pdf</p></div>
    <div class="etapa"><h3>7. Agente y Telegram</h3><p>Claude redacta, el código pone las cifras, el guardrail valida y una plantilla cubre los fallos. Memoria para no repetir alertas.</p><p class="art">modulo3_agente_telegram/</p></div>
    <div class="etapa"><h3>8. Verificación</h3><p>Pruebas automáticas, clon limpio en otra máquina y envío real a Telegram.</p></div>
  </div>
</div>
<div class="tarjeta">
  <h2>La corrección más importante del análisis</h2>
  <p>El primer análisis decía que la lluvia en pico quitaba <b>37 %</b> de los repartidores. Al revisar por qué una hora lluviosa sin bono tenía tan pocos, apareció que el pago en pico seco tenía <b>dos grupos</b>: ~54.5 y ~72.6 MXN, sin nada entre 60 y 65.</p>
  <p>Las tormentas sin bono se pagaron a ~56 MXN: <b>tampoco tenían el recargo habitual</b>. Compararlas contra el promedio de todas las horas secas mezclaba dos efectos. Contra horas secas a tarifa base, la caída es <b>18 %</b>.</p>
  <p><b>Qué cambió:</b> las magnitudes de P2, P3 y P5, la base del motor y su backtest (el sesgo en pico pasó de −0.29 a +0.03). <b>Qué no cambió:</b> el ranking de zonas.</p>
  <p><b>Qué apareció:</b> 348 de las 513 horas saturadas fueron picos secos sin recargo. El hallazgo más grande del mes estaba escondido detrás de la confusora.</p>
</div>
</div>
<div style="height:1rem"></div>
<div class="tarjeta">
  <h2>Decisiones técnicas</h2>
  <table class="datos">
    <tr><th>Decisión</th><th style="text-align:left">Alternativa descartada</th><th style="text-align:left">Por qué</th></tr>
    <tr><td>Reglas calibradas con datos</td><td style="text-align:left">Modelo de machine learning</td><td style="text-align:left">11 lluvias no alcanzan para entrenar; cada acción debe poder explicarse.</td></tr>
    <tr><td>Efectos de zona y de intensidad por separado</td><td style="text-align:left">Tabla zona × intensidad (70 celdas)</td><td style="text-align:left">Celdas con 4–9 horas sobreajustan y dejan huecos.</td></tr>
    <tr><td>Intervalos remuestreando tormentas</td><td style="text-align:left">Remuestrear filas</td><td style="text-align:left">Las horas de una tormenta no son independientes; por filas el intervalo sale falsamente estrecho.</td></tr>
    <tr><td>Umbral de alerta 1.5</td><td style="text-align:left">1.2, 1.35 o 1.8</td><td style="text-align:left">97 % de recall con 150 alertas (11 menos que 1.35); el 100 % tuvo ratio real &gt; 1.2 en el backtest.</td></tr>
    <tr><td>Actuar a 1–2 h, avisar a 3 h</td><td style="text-align:left">Pagar en cuanto se pronostica lluvia</td><td style="text-align:left">El pago no tiene efecto en la hora siguiente (P5).</td></tr>
    <tr><td>Tope de 97 MXN</td><td style="text-align:left">Sin tope</td><td style="text-align:left">No hay datos de cómo responde la flota por encima; sería extrapolar.</td></tr>
    <tr><td>El LLM redacta, el código pone cifras</td><td style="text-align:left">El LLM escribe todo el mensaje</td><td style="text-align:left">Una cifra inventada en una alerta cuesta dinero.</td></tr>
    <tr><td>Claude vía API</td><td style="text-align:left">Modelo local (Ollama)</td><td style="text-align:left">Sin GPU, la latencia local es alta; Ollama queda como alternativa configurable.</td></tr>
    <tr><td>Open-Meteo</td><td style="text-align:left">APIs con clave</td><td style="text-align:left">Sin registro ni clave, pronóstico horario y consulta por lote de coordenadas.</td></tr>
    <tr><td>JSON y archivos locales</td><td style="text-align:left">Base de datos y cola de mensajes</td><td style="text-align:left">Volumen de 14 zonas cada 30 min; se agrega infraestructura cuando el volumen lo exija.</td></tr>
  </table>
</div>
<div class="tarjeta">
  <h2>Prácticas de ingeniería de software en el repositorio</h2>
  <table class="datos">
    <tr><th>Práctica</th><th style="text-align:left">Dónde se ve</th><th style="text-align:left">Qué evita</th></tr>
    <tr><td>Una sola fuente de verdad</td><td style="text-align:left">metricas.py la usan el notebook y el motor</td><td style="text-align:left">Que el análisis y el motor calculen distinto</td></tr>
    <tr><td>Pruebas automáticas</td><td style="text-align:left">tests/ de cada módulo, con pytest</td><td style="text-align:left">Romper algo sin darse cuenta</td></tr>
    <tr><td>Pruebas de casos críticos</td><td style="text-align:left">Hora de Open-Meteo, cifras inventadas, alerta repetida</td><td style="text-align:left">Que vuelvan errores ya corregidos</td></tr>
    <tr><td>Secretos fuera del código</td><td style="text-align:left">.env ignorado por git, .env.example con valores ficticios</td><td style="text-align:left">Publicar claves</td></tr>
    <tr><td>Degradación elegante</td><td style="text-align:left">Plantilla si falla Claude</td><td style="text-align:left">Que una caída del LLM deje sin alerta</td></tr>
    <tr><td>Idempotencia</td><td style="text-align:left">Memoria de envíos, solo marca enviado si Telegram responde ok</td><td style="text-align:left">Mensajes duplicados y fatiga</td></tr>
    <tr><td>Observabilidad</td><td style="text-align:left">logs/*.jsonl con proveedor, latencia, tokens, motivo de rechazo</td><td style="text-align:left">No saber qué pasó en producción</td></tr>
    <tr><td>Modo sin efectos</td><td style="text-align:left">--dry-run y escenarios simulados rotulados</td><td style="text-align:left">Enviar alertas falsas al ensayar</td></tr>
    <tr><td>Reproducibilidad</td><td style="text-align:left">requirements.txt, semilla fija, prueba en clon limpio</td><td style="text-align:left">“En mi máquina funciona”</td></tr>
  </table>
</div>
<div class="tarjeta">
  <h2>Limitaciones que hay que declarar</h2>
  <ul>
    <li>Datos sintéticos de un mes: 11 lluvias, 3 con bono.</li>
    <li>En el histórico llueve igual en las 14 zonas: no hay evidencia de lluvias localizadas.</li>
    <li>El backtest usa lluvia observada: no mide el error del pronóstico.</li>
    <li>El modelo subestima a las zonas críticas fuera de pico; se compensa con una regla.</li>
    <li>El sistema no conoce la tarifa vigente en tiempo real: X es la tarifa base histórica.</li>
    <li>Los efectos del pago son observacionales; el siguiente paso es una prueba A/B.</li>
  </ul>
</div>`;

function construirTextos() {
  // P1–P5
  $("#v-preguntas").innerHTML = PREGUNTAS.map((p, i) => `<details ${i === 0 ? "open" : ""}><summary>${p.p} · ${p.titulo}</summary>
    <div class="resp">${p.resp}</div>
    <div class="cifras">${p.cifras.map(([v, l]) => `<div class="cifra"><b>${v}</b><span>${l}</span></div>`).join("")}</div>
    <ul>${p.puntos.map(t => `<li>${t}</li>`).join("")}</ul>
    <p><b>Lo que los datos no permiten afirmar:</b> ${p.noAfirmar}</p>
    <p>${p.casos.map(c => `<button class="btn" data-caso="${c}">Ver en vivo: ${CASOS.find(x => x.id === c).titulo}</button>`).join(" ")}</p></details>`).join("");

  // Glosario
  const cats = [...new Set(GLOSARIO.map(g => g.cat))];
  let catSel = null;
  const pintar = () => {
    const q = $("#gBuscar").value.trim().toLowerCase();
    const lista = GLOSARIO.filter(g => (!catSel || g.cat === catSel) && (!q || (g.t + g.d + g.ej + (g.pq || "")).toLowerCase().includes(q)));
    $("#gCuenta").textContent = `${lista.length} de ${GLOSARIO.length} términos`;
    $("#gLista").innerHTML = lista.map(g => `<div class="termino"><div class="cat">${g.cat}</div><h4>${g.t}</h4><p>${g.d}</p><div class="ej"><b>En el caso:</b> ${g.ej}</div>${g.pq ? `<div class="pq">${g.pq}</div>` : ""}</div>`).join("");
  };
  $("#gCats").innerHTML = `<span class="chip on" data-c="">Todas</span>` + cats.map(c => `<span class="chip" data-c="${c}">${c}</span>`).join("");
  $("#gCats").onclick = e => { if (e.target.dataset.c == null) return; catSel = e.target.dataset.c || null;
    document.querySelectorAll("#gCats .chip").forEach(c => c.classList.toggle("on", c === e.target)); pintar(); };
  $("#gBuscar").oninput = pintar; pintar();

  // Proceso
  $("#v-proceso").innerHTML = PROCESO_HTML;
}
