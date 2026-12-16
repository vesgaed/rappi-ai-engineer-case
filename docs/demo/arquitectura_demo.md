# Arquitectura de la demo en vivo (simulador)

**Qué es.** Un servicio que simula una tarde de operación en Monterrey con lluvia. Personas reales deciden sobre las zonas
desde un panel web o desde botones en Telegram, y ven el efecto de su decisión frente a no actuar. Es un **adicional**: no
modifica los Módulos 1, 2 y 3; los importa.

**Criterios de éxito**
1. Quien llega entiende qué hacer en menos de un minuto: el panel abre con tres pasos.
2. La demo no depende del LLM ni de Telegram: sin ellos sigue en el panel, con redacción de plantilla.
3. Cada cifra sale del código entregado. Una prueba fija que la primera ronda de `frente_sur` da la salida 2c del
   Módulo 2: Santiago, de 55 a 62 MXN desde las 16:00.
4. Lo simulado nunca se confunde con lo real: todo mensaje lleva `[SIMULACIÓN]` y nada escribe en los datos de los módulos.

## 1. Componentes

```
repository/
├── demo/
│   ├── servidor.py      # http.server: panel + API JSON + reloj; arranca el bot
│   ├── bot.py           # Telegram: getUpdates (long polling), botones inline, edición de tarjetas
│   ├── simulacion.py    # núcleo: una ronda por hora simulada (sin red)
│   ├── mundo.py         # mundo oculto: parámetros reales y resultado de cada hora
│   ├── aprendizaje.py   # Bayes normal-normal por tormenta
│   ├── calibracion.py   # incertidumbre medida en el Módulo 1 (solo lectura)
│   ├── ciudad_b.py      # escalamiento con datos simulados
│   ├── escenarios.py    # tormenta_pico, frente_sur, pronostico_se_cae, lluvia_larga, libre
│   ├── web/             # index.html + app.js + estilos.css (sin frameworks)
│   ├── herramienta_analisis/   # herramienta interactiva del Módulo 1 (un HTML sin internet)
│   ├── datos_simulados/ # lo único que escribe la demo (fuera de Git)
│   ├── Dockerfile
│   └── tests/
└── docker-compose.yml   # servicio "demo"
```

**Patrón:** el mismo del resto del sistema.
- **Núcleo puro y determinista:** `simulacion`, `mundo`, `aprendizaje`, `ciudad_b`. Sin red; misma semilla, mismo resultado.
- **Bordes con I/O:** `servidor` y `bot`.
- **Un solo estado en memoria, protegido por un candado.** El panel y el bot lo cambian siempre por el mismo controlador.
  El candado nunca se sostiene durante una llamada al LLM o a Telegram.

**Reutilizado sin copiar:**

| Módulo | Qué usa la demo |
|---|---|
| 1 | `metricas.py` (base comparable, eventos de lluvia) y las tablas de `data/insights` |
| 2 | `reglas.evaluar_pronostico`, `deduplicacion.evaluar_deduplicacion`, `motor.formatear_alerta_texto` |
| 3 | `llm.redactar_frases` (LLM con guardrail y reintento), `prompts.renderizar_mensaje` / `renderizar_consolidado` / `validar_frases`, `agrupar_alertas_antifatiga` |

Solo librería estándar para servidor, bot y simulación (más pandas, numpy y shapely, ya en `requirements.txt`).

## 2. Una ronda

```mermaid
sequenceDiagram
    participant R as Reloj (30 s = 1 h)
    participant S as Simulación
    participant M as Motor (Módulo 2)
    participant A as Redacción (Módulo 3)
    participant T as Telegram / Panel
    participant W as Mundo oculto
    R->>S: nueva hora t
    S->>S: pronóstico t+1..t+3 (escenario + inyectada; el mundo decide si lo anunciado a 3 h llega)
    S->>M: evaluar_pronostico(pronóstico, t, lo que el sistema cree hoy)
    M-->>S: alertas → evaluar_deduplicacion (memoria propia de la simulación)
    S->>A: máx. 3 tarjetas + 1 consolidado (LLM con guardrail o plantilla)
    A-->>T: tarjeta con botones [Aprobar de X a Y] [No actuar]
    Note over R,T: hay 30 s para decidir; al pasar la hora, lo pendiente queda como no actuó
    T->>S: decisión (la primera pulsación gana)
    R->>W: resolver t+1 con la decisión y sin ella, mismo ruido
    W-->>S: ratio, pedidos, costo
    S->>S: al cerrar una tormenta, actualiza lo que cree
    S-->>T: resultado de la hora
```

- **Botones.** Acción inmediata: `Aprobar de X a Y MXN` / `No actuar`. Pre-alerta: `Seguir vigilando` / `Subir ya`
  (deja ver el costo de adelantarse). Consolidado: `Aprobar todas` / `No actuar`; aprueba solo sus acciones inmediatas, las
  pre-alertas del consolidado no gastan.
- **El pago** rige desde `aplicar_desde` de la alerta, igual que en el motor real, al menos 3 horas, y se renueva mientras siga
  lloviendo en la zona (la deduplicación no vuelve a avisar del mismo evento). Hay un solo pago por zona y evento: dos
  aprobaciones que se tocan se unen. El monto extra de cada hora es Y menos la tarifa base de esa hora. Supuesto de la simulación.
- **Cada sesión tiene su identificador** en las tarjetas: un botón de una simulación anterior no decide en la nueva, y al
  arrancar el bot descarta las pulsaciones que Telegram tenía guardadas.
- **El reloj espera a Telegram.** No avanza mientras queden mensajes de la ronda sin enviar, así el panel y el grupo no se
  desfasan. Los envíos van en cola, con 3.1 s entre mensajes (límite de grupos: ~20 por minuto).

## 3. El mundo oculto

Al empezar, el mundo sortea sus parámetros reales con una semilla visible (misma semilla, mismo mundo). Siempre dentro de la
incertidumbre medida en el Módulo 1:

| Parámetro | Dónde lo sortea | De dónde sale |
|---|---|---|
| Δ flota con lluvia por zona | media del Módulo 1 ± 1.645 × su error estándar | Bootstrap por evento de lluvia (horas con lluvia y sin bono). `sensibilidad_zona.csv` trae el IC del Δ ratio, no el de la flota, por eso se calcula en `calibracion.py`, en solo lectura |
| k (respuesta al pago) | uniforme en el IC 90 % | 2.44–2.99 % de flota por MXN (`respuesta_earnings.csv`) |
| Confiabilidad del pronóstico a 3 h | uniforme 60–90 % | **Supuesto de la simulación**, no un dato medido. El presentador puede forzar "llega" o "se cae" |

**Resultado de cada zona-hora.** Es la misma fórmula del motor, con el Δ zona del mundo en lugar del estimado:

```
Δrt          = (1 + Δzona) (1 + Δtramo) / (1 + Δmedia) − 1
pedidos      = base × (1 + Δpedidos del tramo)
repartidores = base × (1 + Δrt + k × extra) × e^(ε_tormenta + ε_hora)
```

**El ruido tiene dos niveles**, porque así es el residuo real:
- un efecto por tormenta y zona (σ ≈ 0.12 en log);
- un ruido por hora (σ ≈ 0.13).

Los dos se estiman al arrancar con los residuos del mismo modelo, en horas con lluvia y sin bono del Módulo 1: varianza
entre eventos y varianza dentro de cada evento. El ruido se aplica una sola vez, a los repartidores y por lo tanto al ratio.
Es determinista por (semilla, zona, hora): el contrafactual "sin actuar" usa exactamente el mismo ruido.

**El mundo nunca usa lo que cree el sistema.** Si lo usara, el aprendizaje sería circular.

**Choques manuales.** Mueven repartidores o pedidos de una zona solo durante la hora siguiente: en los datos, el desvío de una
hora no predice el de la siguiente. Esas horas no se usan para aprender.

## 4. Aprendizaje

Es una actualización bayesiana normal-normal. **La unidad de evidencia es la tormenta, no la hora**: una tormenta larga no da
una confianza falsa.

- **A priori:** la media del Módulo 1, con la varianza de su incertidumbre medida.
- **Al cerrar una tormenta en una zona** (primera hora con menos de 0.5 mm/h), entra un solo dato: el promedio de sus horas,
  con varianza `σ_tormenta² + σ_hora² / n`.
- **Estimación nueva:** el promedio de lo que se creía y lo observado, ponderado por su precisión:

```
precisión_nueva = 1/var_previa + 1/var_obs
media_nueva     = (media_previa/var_previa + obs/var_obs) / precisión_nueva
```

**Qué aprende, sin mezclar los parámetros:**

| Parámetro | De qué horas | Dato por hora |
|---|---|---|
| Δ flota por zona, en log(1 + Δ) | Con lluvia y **sin** pago extra | log(nivel observado ÷ factor del tramo) = log(1 + Δzona) + ε |
| k (global) | Con lluvia y **con** pago extra | (nivel observado − nivel esperado sin pago con el Δzona estimado) ÷ extra. **Un solo dato por evento de ciudad** (la lluvia del histórico es de ciudad), con la incertidumbre del Δzona estimado sumada a su varianza |
| Pronóstico a 3 h (Beta-Binomial) | Lluvia anunciada a 3 h que llegó o se cayó | **Solo se informa.** No cambia la regla del motor que se evalúa |

**Solo aprende de lo observado**: los repartidores que se conectaron. Nunca del contrafactual. Lo aprendido entra al motor en
la ronda siguiente: el motor recibe las tablas del Módulo 1 con el Δ flota y el k que el sistema cree hoy.

**Qué se puede y qué no se puede afirmar:**

- **Dentro de una tarde se aprende poco.** Cada zona ve una tormenta: con un solo dato, la estimación puede acercarse o
  alejarse del valor del mundo. Lo que baja siempre es la incertidumbre, y eso es lo que muestran el cierre y la revelación.
  El aprendizaje acumulado se ve en Ciudad B, con muchas tormentas.
- **El marcador muestra la lógica, no prueba que el pago funcione.** El mundo responde al pago con la misma fórmula del motor
  (k dentro de su IC 90 %) y el pronóstico a 1–2 h es exacto. Por eso, aprobar casi siempre evita la saturación. La evidencia
  de que el modelo acierta es el backtest del Módulo 2, no la demo. El panel lo dice junto al marcador.
- **En la operación real**, además del parámetro, puede estar mal la forma del modelo; por ejemplo, la respuesta al pago puede
  saturarse antes de 97 MXN.
- **Simplificación:** el efecto de cada tormenta se sortea por zona. En el histórico la lluvia es de ciudad, así que las zonas
  de un mismo evento estarían correlacionadas. Por eso k aprende una vez por evento.

## 5. Ciudad B (escalamiento, datos simulados)

- **Qué se transfiere.** Una ciudad nueva no tiene las mismas zonas que Monterrey, así que no se transfiere zona por zona. Se
  transfiere su distribución: la Δ flota de una zona típica (−17 %) y cuánto varía entre zonas, más el error de estimación.
  Ese es el a priori "con Monterrey". Se compara contra arrancar sin información (media 0, desviación 0.5).
- **Cómo se mide.** Se simulan 200 ciudades por caso y N tormentas en cada una, sin Telegram ni LLM. Se grafica el error medio
  al estimar la Δ flota de sus 14 zonas, con la banda p10–p90. Correrlo toma menos de un segundo.
- **Ciudad parecida:** sus zonas salen de la misma distribución que las de Monterrey. Por construcción el a priori está bien
  centrado: antes de datos el error es 7.6 pp contra 17.2 pp sin información, y la ventaja se reduce con cada tormenta.
- **Ciudad distinta** (la flota reacciona a la mitad): el a priori está mal centrado. Antes de datos es apenas peor que no saber
  nada (8.9 pp contra 8.7 pp). Desde la primera tormenta vuelve a ayudar porque es ancho: los datos propios lo corrigen rápido.
  Tras 20 tormentas el arranque ya casi no importa (2.2 pp contra 2.3 pp).
- **Qué no prueba:** que una ciudad real se parezca a Monterrey. Eso se decide con los datos de la ciudad nueva.
- **Qué cambia por ciudad:** polígonos, tarifas base, sensibilidad por zona y umbrales.
- **Qué se comparte:** código, motor, prompts, guardrail y formato.
- **Costo:** 100 ciudades × 40 alertas por día (supuesto de volumen) × $0.0002 por alerta (medido con Haiku) ≈ $0.80 diarios ($12 con Sonnet).

## 6. Seguridad y costo

- **Claves solo en `.env`.** La imagen Docker no lo copia; `docker compose` lo pasa como variables. El token del bot nunca se
  imprime ni se registra; una prueba verifica que no viaja en lo que se envía a Telegram.
- **Presentador:** sin `DEMO_CLAVE`, quien abre el panel lo controla. Es seguro en el uso normal porque el servidor y Docker
  escuchan solo en `127.0.0.1`. Para compartir por internet (ngrok en el anfitrión) se define `DEMO_CLAVE`: se compara en
  tiempo constante y, si tiene menos de 10 caracteres o es un ejemplo conocido, se reemplaza por una temporal que solo ve la consola.
- **Participantes:**
  - no cambian la configuración ni reinician (403);
  - inyectan lluvia solo si el presentador lo habilita, y una sola vez cada 30 s para toda la sala;
  - los nombres no se verifican: las asignaciones de zonas funcionan "por honor" (es una demo, no un sistema de usuarios);
    la sala admite hasta 60 participantes;
  - el panel escribe todo texto con `textContent`, así que un nombre con HTML no se ejecuta;
  - cuerpo de petición máximo de 16 KB; un `Content-Length` inválido se rechaza.
- **LLM:** redacta los mensajes que van a Telegram; el panel muestra la plantilla. Tope de gasto: 30 redacciones por sesión (~$0.006 con Haiku, el modelo por defecto; ~$0.10 con Sonnet). Después, plantilla.
- **Aislamiento:** una prueba compara el hash de todos los archivos de datos de los tres módulos antes y después de una
  simulación completa y de Ciudad B. Las únicas excepciones son deliberadas: **"Enviar ejemplo a Telegram"** y **"Enviar con el clima REAL"** ejecutan el
  agente del Módulo 3 (tormenta simulada o clima de ahora) y, como cualquier corrida del agente, escriben en `logs/` y envían al grupo.

## 7. Pruebas (`demo/tests`, 30, sin red)

| Área | Qué fija |
|---|---|
| Mundo | Misma semilla, mismo mundo y mismo ruido; parámetros dentro del IC del Módulo 1; calibración medida de los datos |
| Mismo código | La primera ronda de `frente_sur` reproduce la salida 2c (55 → 62 MXN desde las 16:00) |
| Decisiones | El pago cambia el resultado solo desde `aplicar_desde`; el contrafactual usa el mismo ruido; aprobar evita saturaciones con costo; un pronóstico que se cae no gasta |
| Pagos | Un consolidado no paga pre-alertas; nunca hay dos pagos de la misma zona a la vez; el pago se renueva mientras sigue lloviendo |
| Reglas de decisión | La primera pulsación gana; una zona asignada rechaza a otra persona; el reloj no espera: al pasar la hora (o con ⏭) lo pendiente queda como "no actuó" |
| Demo guiada | La lluvia inyectada a +1 h se evalúa al momento; una tormenta de dos horas da un solo aviso; un pronóstico a 3 h que no llega solo vigila y no gasta; el resultado trae pedidos y repartidores con y sin la decisión |
| Aprendizaje | Converge al valor del mundo; una tormenta larga no da confianza falsa; Δ zona solo aprende de horas sin pago y k solo de horas con pago, una vez por evento; el motor recibe lo aprendido sin mutar las tablas originales |
| Ciudad B | Promedia muchas ciudades con banda p10–p90; el a priori ayuda en la parecida; en la distinta, los datos propios lo corrigen y el arranque deja de importar; "desde cuándo gana" excluye la tormenta 0 y los cruces que se revierten |
| Bot | Tarjetas con botones (3 + consolidado); una sola aprobación; edición de la tarjeta; el token no aparece en lo enviado; una tarjeta de una sesión anterior no decide |
| Servidor | Estado responde; con `DEMO_CLAVE` definida, acciones del presentador sin clave o con clave mala → 403; sin `DEMO_CLAVE`, el panel local controla; el envío de ejemplo corre el agente con tormenta simulada y el real con `--confirmar-sin-riesgo`; cuerpos o claves malformados se rechazan sin tumbar la conexión |
| Aislamiento | Los datos de los tres módulos no cambian |

## 8. Cómo se ve

Capturas reales del panel (`tormenta_pico`, semilla 7, redacción con plantilla).

**Controles del presentador** (con `DEMO_CLAVE` definida, solo con `?clave=`): envío de ejemplo a Telegram, reloj, escenario
y semilla, pronóstico a 3 h, asignación de zonas, choque y envío con el clima real.

![Panel del presentador](capturas/panel_presentador.jpg)

**Una ronda.** El mapa colorea cada zona por su ratio. Las tarjetas son las mismas que llegan a Telegram: tres individuales y
un consolidado. Cada una muestra quién decidió.

![Decisiones de la ronda](capturas/decisiones.jpg)

**Al terminar.** La revelación muestra lo que el mundo tenía oculto, lo que el sistema creía al empezar, lo que creyó al final y
cuánto bajó su incertidumbre. Debajo, el marcador (con la decisión y sin ella), lo aprendido y los mensajes.

![Revelación](capturas/revelacion.jpg)

**Ciudad B.** Error de estimación por tormenta en 200 ciudades simuladas, arrancando con el a priori de Monterrey o sin
información.

![Ciudad B](capturas/ciudad_b.jpg)

**Módulos.** La herramienta interactiva del Módulo 1, la salida 2c del Módulo 2 con sus umbrales y el guardrail del Módulo 3,
que se puede probar en vivo.

![Módulos](capturas/modulos.jpg)

**Cómo funciona.** El diagrama de la ronda y la fórmula del mundo, dentro del mismo panel.

![Cómo funciona](capturas/como_funciona.jpg)

## 9. Fuera de alcance

- **Producción real:** usuarios, base de datos o alta disponibilidad. La simulación es efímera.
- **Motor de balance** (subir o bajar el pago sin lluvia, volver a la base). Está diseñado como siguiente paso del simulador;
  no está construido.
- **Datos de operación en vivo.** El caso no los entrega, así que la demo no simula señales en vivo más allá del choque manual.
