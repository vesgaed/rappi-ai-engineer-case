# Diseño: demo en vivo y simulador de operación

**Estado:** aprobado por el usuario el 15 de diciembre de 2026, con la ampliación del motor (sección 5bis)

## 1. Para qué

En la presentación, el caso pide que el agente envíe **en vivo** al menos un mensaje real a Telegram. Este simulador cumple con eso y además muestra capacidad, sin tocar lo que se evalúa:
- Una persona del panel **abre una URL o entra al grupo de Telegram y toma decisiones reales sobre zonas** durante una tormenta simulada.
- Ve qué habría pasado con su decisión y sin ella.
- Ve cómo el sistema **aprende** de lo que observa.
- Puede **recorrer cada módulo**: el análisis del Módulo 1, el motor y el agente.

**Éxito:**
1. El evaluador entiende qué hacer sin explicación, en menos de 1 minuto.
2. La demo de 5 minutos no falla, aunque se caiga internet o el LLM.
3. Cada cifra en pantalla sale del mismo código que se entrega en los módulos.
4. Lo simulado nunca se confunde con la evidencia real.

## 2. Objetivos, no objetivos y anti-objetivos

**Objetivos:**
- Un servicio dockerizado.
- Un grupo de Telegram con botones.
- Un panel web que el evaluador abre por ngrok.
- Reloj rápido con pausas.
- Inyección de lluvia.
- Mundo oculto con aprendizaje bayesiano.
- Apartado "Ciudad B".
- Recorrido por los módulos, con la herramienta de análisis integrada (Bloque 2).
- Documentación de arquitectura y un PDF con capturas.

**No objetivos:**
- Producción real: usuarios, base de datos o alta disponibilidad.
- Varias ciudades reales.
- App móvil.
- Persistir datos entre reinicios. La simulación es efímera; solo se guardan sus logs.

**Anti-objetivos.** Aunque funcione, sería un fracaso si:
- algún dato simulado llega a `modulo1_diagnostico/data/` o a la memoria real del agente;
- el evaluador puede cambiar la configuración o ver claves;
- la demo depende de que el LLM responda;
- se parece a un producto de Rappi (logo, colores de marca). Es una herramienta del caso, con estilo neutro.

## 3. Restricciones

- **Python 3.14 y solo la biblioteca estándar** para servidor, bot y simulación, igual que los Módulos 2 y 3. pandas y shapely ya están en `requirements.txt`. Sin frameworks web ni librerías de Telegram.
- **Reutiliza el código entregado**, sin copiarlo:
  - del Módulo 2: `reglas.evaluar_pronostico` y `deduplicacion.evaluar_deduplicacion`;
  - del Módulo 3: `llm.redactar_frases`, `prompts.renderizar_mensaje` y `prompts.validar_frases`.
- **Claves solo en `.env`,** que nunca se muestra ni se copia a la imagen Docker.
- **Corre en el portátil Surface del presentador** (sin GPU). El LLM es la API de Anthropic; Ollama queda como perfil opcional de Docker.
- **ngrok corre en el equipo anfitrión,** no dentro del contenedor.

## 4. Enfoques considerados

| Enfoque | A favor | En contra | Decisión |
|---|---|---|---|
| **A. Un servicio Python:** bot por *long polling* + panel web propio (`http.server`) | Sin dependencias nuevas; reutiliza el motor directo; el bot no necesita URL pública; reloj y pausas fáciles de controlar | Hay que escribir el HTML/JS del panel | **Elegido por el usuario** |
| B. Streamlit para el panel + bot aparte | Panel rápido de armar | Streamlit recalcula la página en cada clic: complica el reloj con pausas; dependencia pesada | Descartado |
| C. Todo en Telegram, sin panel | Lo más simple | No permite "ver cada módulo" en una URL; menos intuitivo para probar | Descartado |

## 5. Cómo funciona

### 5.1 Piezas

```
repository/demo/
├── servidor.py        # http.server: panel + API JSON; arranca el bot y el reloj
├── bot.py             # Telegram: getUpdates (long polling), botones inline, callbacks
├── simulacion.py      # núcleo puro: estado → evento → estado nuevo
├── mundo.py           # mundo oculto: parámetros reales sorteados y resultado de cada hora
├── aprendizaje.py     # actualización bayesiana de parámetros por zona
├── ciudad_b.py        # apartado de escalamiento con datos simulados
├── web/               # index.html + app.js + estilos (panel)
├── herramienta_analisis/   # Bloque 2: se MUEVE aquí desde presentacion/ (única fuente); construir.py ajusta sus rutas
├── datos_simulados/   # todo lo que escribe la demo (fuera de Git, salvo .gitkeep)
├── Dockerfile
└── tests/
docker-compose.yml     # servicio "demo"; perfil opcional "ollama"
```

**Patrón:** igual que el resto del sistema.
- **Núcleo puro:** `simulacion.py`, `mundo.py`, `aprendizaje.py` y `ciudad_b.py`.
- **Bordes con I/O:** `servidor.py` y `bot.py`.
- **Un solo estado en memoria,** protegido por un candado. Lo modifican tanto el bot como el panel, siempre con la misma función: `aplicar(estado, evento)`.

### 5.2 Roles

| Rol | Cómo entra | Qué puede hacer |
|---|---|---|
| **Presentador** | Panel con `?clave=<DEMO_CLAVE>` (en `.env`) | Todo: reloj, escenarios, inyectar lluvia, asignar zonas, reiniciar, cambiar entre LLM y plantilla |
| **Participante** (evaluador) | URL de ngrok con un nombre, o el grupo de Telegram | Decidir sobre sus zonas (o todas si no hay asignación); inyectar lluvia si el presentador lo habilita; recorrer módulos y Ciudad B |

Cada participante que entra al panel (con un nombre) o pulsa un botón en el grupo aparece en la lista del presentador. Ahí el presentador le asigna zonas: por ejemplo, "Ana: Santiago y Carretera Nacional", o "toda la ciudad".

Si una zona tiene responsable, solo esa persona puede decidirla. A los demás, Telegram les responde con un aviso emergente: "Esta zona la decide Ana".

### 5.3 Una ronda

El reloj simulado avanza **una hora cada 20 s**. Se puede pausar, poner en ×2 o saltar a la próxima decisión. En cada hora:

1. **Pronóstico.** La lluvia a +1, +2 y +3 h por zona sale de tres fuentes, que se combinan:
   - el escenario elegido;
   - lo que se inyectó;
   - el "mundo", que decide si un pronóstico a 3 h llega o se cae.
2. **Motor.** `reglas.evaluar_pronostico` entrega las alertas con los parámetros que el sistema **cree hoy**: los del Módulo 1, ajustados por lo aprendido. Después pasan por `evaluar_deduplicacion`, con memoria propia de la simulación.
3. **Mensajes.** Primero llega un mensaje de indicación, por ejemplo "🧭 Ronda 11:00 · tormenta entrando por el sur · 3 decisiones". Luego, una tarjeta por zona con el mismo mensaje del Módulo 3 (LLM + guardrail, o plantilla) y botones:
   - **Acción inmediata:** `[✅ Aprobar de X a Y MXN]` `[❌ No actuar]`.
   - **Pre-alerta:** `[👀 Seguir vigilando]` `[✅ Subir ya]`. "Subir ya" deja ver el costo de adelantarse.

   Las zonas que pasan de 3 van a un consolidado con `[✅ Aprobar todas]`.
4. **Pausa.** Con decisiones pendientes, el reloj **se detiene sin límite de tiempo**. El presentador puede pulsar `⏭`: lo pendiente queda como "no actuó".
5. **Decisión.** La primera pulsación gana. El mensaje de Telegram y la tarjeta del panel se editan a "✅ Aprobado por Ana · 11:03", y los botones desaparecen en los dos lados.
6. **Resultado.** Al avanzar la hora, el mundo calcula el resultado real de cada zona dos veces, con el mismo ruido: con la decisión tomada y sin actuar. Se publica: "Santiago 12:00 · ratio 1.4 con tu decisión · 3.9 sin actuar · costo 41 MXN × 16 pedidos". El pago rige desde `aplicar_desde`, igual que en el motor real.
7. **Aprendizaje.** El sistema actualiza sus estimaciones con lo observado (5.5) y las usa en la hora siguiente.

**Al terminar** (botón del presentador o fin del escenario):
- un **marcador**: saturaciones evitadas, MXN gastados, decisiones a tiempo y falsas alarmas pagadas;
- la **revelación**: "el mundo tenía Santiago −38 %; el sistema empezó en −40 % y terminó en −39 %".

### 5.4 Mundo oculto

Al iniciar, el mundo sortea sus parámetros reales con una semilla visible, para que se pueda repetir. Los sortea dentro de la incertidumbre medida en el Módulo 1:
- **Δ flota con lluvia por zona:** dentro de su propio IC 90 %. Ese intervalo **no** está en `sensibilidad_zona.csv`, porque allí el IC es de Δ ratio. Al arrancar, la demo lo calcula en solo lectura desde `modulo1_diagnostico/data/processed/`, con el mismo bootstrap por evento del notebook. *(Decisión de quien construye: no se toca ningún entregable del Módulo 1.)*
- **k:** dentro de 2.44–2.99 %.
- **Confiabilidad del pronóstico a 3 h:** valor oculto entre 0.6 y 0.9. Es la probabilidad de que la lluvia anunciada llegue. El presentador puede forzarla con "llega" o "se cae". **Es un supuesto de la simulación**, no un dato medido, y así se rotula.

**Resultado de cada hora.** Usa **la misma fórmula que el motor**, Δrt = (1+Δzona)(1+Δtramo)/(1+Δmedia) − 1, con el Δzona del mundo en lugar del estimado:
- pedidos = base × (1 + Δ pedidos por tramo) × ruido;
- repartidores = base × (1 + Δrt + k_mundo × extra) × ruido.

**Ruido en dos niveles,** porque así es el residuo real (revisión contradictoria): un **efecto por tormenta** (desviación ≈ 0.10 en log) que se sortea al empezar cada tormenta y vale para todas sus horas, más un ruido por hora (≈ 0.15). Las dos cifras se recalculan en solo lectura desde los residuos del backtest. El ruido se aplica una sola vez, al ratio, para no duplicar la varianza.

**Los choques manuales duran una hora.** Si alguien baja los repartidores de una zona, el cambio vale solo para esa hora, porque en los datos el desvío de una hora no predice el de la siguiente (correlación −0.01). El panel lo dice junto al deslizador.

**Mundo mal especificado (opcional).** El presentador puede activar un escenario en el que el mundo usa otra forma: por ejemplo, un efecto de lluvia que crece con la intensidad. Así se ve que el aprendizaje no es tautológico y que el sistema se puede equivocar.

Así, lo que se aprende (Δzona y k) es exactamente lo que consume `evaluar_pronostico`, y la revelación compara el mismo parámetro. *(Decisión de quien construye.)*

**El mundo nunca usa los parámetros que cree el sistema.** Sin esa separación, el aprendizaje sería circular.

### 5.5 Aprendizaje

Es una actualización bayesiana normal-normal (empirical Bayes):
- **A priori:** media del Módulo 1; varianza a partir del ancho de su IC.
- **La unidad de evidencia es la tormenta, no la hora.** Al cerrar cada tormenta se agrega un dato: el promedio de sus horas, con varianza = efecto por tormenta + ruido por hora ÷ n horas. Así, una sola tormenta no da una confianza falsa.
- **Estimación nueva:** promedio ponderado por precisión entre lo que se creía y lo observado.
- **Solo aprende del resultado observado, nunca del contrafactual.**

Qué aprende, sin mezclar los dos parámetros:
- **Δ flota por zona:** solo de horas con lluvia **sin pago extra** (no actuó o no hubo alerta);
- **k:** solo de horas **con pago extra**, descontando el Δzona estimado. Si en una ronda todo se aprobó, k no se actualiza en las horas con lluvia de esa zona. Se declara en el panel;
- confiabilidad del pronóstico a 3 h (Beta-Binomial: llegó o no llegó). **Solo se informa:** aparece en "Qué aprendió" y en el texto de la pre-alerta ("los pronósticos a 3 h llegaron 7 de 10 veces"). No cambia las decisiones del motor, para no modificar la regla que se evalúa. *(Decisión de quien construye.)*

**Panel "Qué aprendió el sistema":** por parámetro, muestra el valor inicial, el valor actual, su intervalo y **cuántas tormentas lo respaldan**. El valor real se muestra solo en la revelación. Una nota aclara: "en la simulación el modelo coincide con el mundo por construcción; en la operación real, además del parámetro, puede estar mal la forma del modelo".

### 5.6 Ciudad B (escalamiento, datos simulados)

Una pestaña propia, titulada **"Escalamiento a otras ciudades · demostración con datos simulados"**:
- "Ciudad B" usa las mismas 14 formas de zona, con otros parámetros ocultos y otra semilla.
- Corre N tormentas simuladas en segundos, sin Telegram ni LLM.
- Un gráfico compara, tormenta a tormenta, el error de estimación en dos casos:
  1. **arrancando con los valores de Monterrey;**
  2. **arrancando sin información.**
- **Dos casos:** Ciudad B **parecida** a Monterrey, donde el prior ayuda, y Ciudad B **distinta** (por ejemplo, la flota responde a la mitad de la lluvia), donde el prior de Monterrey al principio **estorba** y se ve cuántas tormentas tarda en corregirse. No se presenta como "siempre gana".
- **Texto de arquitectura:** qué cambia por ciudad (polígonos, configuración, tarifas base, umbrales), qué se comparte (código, motor, prompts) y el costo: 100 ciudades × 40 alertas por día ≈ $12 diarios con Sonnet. A escala, las ciudades con pocos datos se apoyan en el promedio de las demás (modelo jerárquico).

Todo lo de Ciudad B se escribe solo en `demo/datos_simulados/ciudad_b/`.

### 5.7 Panel web

El panel abre en la pestaña **Simulación**. Arriba, siempre visible, un **"Cómo probar"** de tres pasos: escribe tu nombre → espera una decisión o inyecta lluvia → aprueba o no y mira el resultado.

```
┌ Demo · Alertas por lluvia (Monterrey) ──── [Simulación] [Módulos] [Ciudad B] [Cómo funciona]
│ 🕐 11:00 ⏸ pausado: 3 decisiones   ▶ ⏸ ×2 ⏭ 🔁   (solo presentador)
├──────────────────────────────┬───────────────────────────────────────────┐
│  Mapa de las 14 zonas        │  Decisiones pendientes                    │
│  (color = ratio de la hora)  │  🚨 SANTIAGO · CRÍTICO … [Aprobar][No]    │
│                              │  🚨 CARRETERA NACIONAL … [Aprobar][No]    │
│  🌧️ Inyectar lluvia:          │  Resultados de la última hora             │
│  zona ▾  mm/h ▾  en +1/+2/+3h│  Santiago 1.4 con decisión · 3.9 sin      │
├──────────────────────────────┴───────────────────────────────────────────┤
│ Marcador · Qué aprendió el sistema · Mensajes enviados a Telegram (feed) │
└──────────────────────────────────────────────────────────────────────────┘
```

**Pestañas:**
- **Módulos:**
  - la herramienta de análisis del Módulo 1 (filtros, gráficos, glosario, matemáticas);
  - el Módulo 2: salida 2c, backtest y umbrales;
  - el Módulo 3: diseño del mensaje, guardrail en vivo (se pega un texto y se ve qué rechaza) y costos.
- **Cómo funciona:** el diagrama de arquitectura y el recorrido de los datos.

**Actualización:** el navegador consulta `/api/estado` cada 2 s (menos peticiones por ngrok). No hay WebSockets.

**Concurrencia:** `ThreadingHTTPServer`. El candado del estado se toma solo para leer o aplicar un evento; **nunca durante una llamada al LLM o a Telegram**, que corren en un hilo de trabajo y aplican su resultado como un evento más.

**Mensajes simulados:** el feed muestra lo mismo que se envía a Telegram, con la marca `[SIMULACIÓN]`.

### 5.8 Telegram

- **Bot y destino.** El bot existente (`TELEGRAM_BOT_TOKEN`) escribe en el **grupo** indicado en `TELEGRAM_CHAT_ID`. El presentador cambia ese valor del chat privado al grupo.
- **Long polling.** Usa `getUpdates` con `timeout=25` en un hilo propio. Procesa `callback_query` (botones), `/start` y la entrada al grupo.
- **Respuestas y ediciones.** Responde a cada callback con `answerCallbackQuery` y edita el mensaje con `editMessageText`.
- **Límites de envío.** Respeta el límite de Telegram: ~20 mensajes por minuto en grupos, con una cola y una pausa entre envíos. **El reloj espera a la cola:** no avanza de hora mientras queden mensajes de la ronda sin enviar, así el panel y Telegram nunca se desfasan. Para eso, en Telegram cada ronda va en máximo 4 mensajes (indicación + 3 tarjetas; el resto, en el consolidado).
- **Errores esperables.** Se ignora el error 400 "message is not modified" al editar. Mientras el bot escucha, no se usa `--verificar-telegram`, porque dos lectores de `getUpdates` chocan (409); el panel muestra el estado del bot en su lugar.
- **Si Telegram no responde,** la demo sigue en el panel y se avisa en pantalla.
- **Marca en Telegram.** Todos los mensajes de la simulación llevan `[SIMULACIÓN]`, también en Telegram. Es lo que ya hace `renderizar_mensaje` con `simulacion=True`.
- **Envío real.** El botón del presentador "Enviar alerta real con clima de ahora" ejecuta el agente del Módulo 3 con `--enviar --confirmar-sin-riesgo --sin-memoria`. `--sin-memoria` es necesario: sin él, si un ensayo de menos de 3 h ya avisó esas zonas, la memoria las suprime y no sale nada. Una prueba lo cubre. Es la operación real; la prueba de aislamiento cubre solo la simulación y Ciudad B, no este botón.
- **En la presentación, el envío real va primero y por terminal** (5 min del Módulo 3). El simulador se muestra después, o en el Q&A, y lo conduce el presentador. El evaluador recibe el enlace para probarlo por su cuenta.

### 5.9 Docker y ngrok

- **Arranque.** `docker compose up` levanta `demo` en el puerto 8080 y lee `.env` como `env_file`. El perfil `ollama` es opcional: `docker compose --profile ollama up`.
- **Imagen.** `python:3.14-slim` + `requirements.txt`. El código se copia; `.env` no.
- **ngrok.** En el anfitrión se corre `ngrok http 8080` y se comparte la URL con el evaluador. El README explica cómo instalarlo y autenticarlo.
- **Sin Docker.** `python demo/servidor.py` hace lo mismo.

### 5.10 Seguridad y costo

- **Clave del presentador.** Sin `DEMO_CLAVE`, los controles del presentador se apagan.
- **Límites para participantes:**
  - no pueden ver ni cambiar la configuración;
  - no pueden reiniciar;
  - pueden inyectar lluvia como máximo 1 vez cada 30 s y solo si el presentador lo habilita.
- **Tope de gasto del LLM:** máximo 30 redacciones por sesión (~$0.10 con Sonnet). Después se usa plantilla y se avisa.
- **Respuestas HTML.** El HTML escapa todo texto que venga de participantes, como sus nombres.

## 5bis. Motor de balance: subir y bajar, no solo con lluvia (adicional del simulador)

> **Decisión del usuario (16 dic): el Módulo 2 entregado queda como lo pide el enunciado:** alertas por clima (2a, 2b, 2c). El motor de balance **no entra al Módulo 2**. Vive en `demo/` como un adicional del simulador, para responder en el Q&A "¿y si no llueve?". Todo lo de esta sección aplica solo al simulador.

**Decisión del usuario (15 dic):** el motor no se limita a la lluvia. Recomienda **subir o bajar** el pago ante desbalances entre pedidos y repartidores, con la misma fórmula de X a Y y el mismo objetivo (ratio 1.2).

**Ajustado tras la revisión contradictoria y la de cumplimiento** (ver `docs/revision_critica.md`, C25–C36). La forma depende de qué datos tiene el sistema de verdad:

| # | Disparador | Datos que usa | ¿Existe en la operación real? | Dónde vive |
|---|---|---|---|---|
| 1 | **Lluvia pronosticada** (existente, salida 2c fija por prueba) | Open-Meteo + tablas del Módulo 1 | Sí | Módulo 2 (sin cambios) |
| 2 | **Plan del día: horas pico que quedarían a tarifa base** | Horario pico + ratio pico histórico por zona | Sí: todo se conoce de antemano | Simulador (en el Módulo 1 queda como recomendación de P4/P5) |
| 4 | **Volver a la base** cuando termina una lluvia que el propio motor alertó | La recomendación que el propio sistema emitió + pronóstico | Sí: el sistema conoce su propia recomendación | Simulador (siguiente paso declarado) |
| 3 | **Desvío observado** (menos repartidores o más pedidos de lo esperado ahora) | Repartidores y pedidos de la hora en curso | **No:** requiere datos de operación en vivo, que el caso no entrega | **Solo simulador**, rotulado "monitoreo · requiere datos en vivo" |

### Por qué el 3 queda fuera del motor evaluado

- **Es reactivo.** El dato es horario y la hora ya pasó cuando se decide. El enunciado pide pasar de reactivo a proactivo.
- **No predice.** Tras horas con desvío ≤ −15 %, la hora siguiente vuelve a la base: +0.1 % en promedio, n=670.

En el simulador sirve para mostrar cómo se integraría en producción una señal en vivo. No se vende como predicción.

### Reglas

- **Un solo estado por zona:** la tarifa objetivo vigente, con la hora desde la que rige. Nunca se envían dos recomendaciones de SUBIR distintas para la misma zona y hora. Prioridad: lluvia > desvío > plan.
- **Histéresis:** se sube con un ratio proyectado ≥ 1.5 (umbral actual). Se baja solo si el ratio proyectado a tarifa base es ≤ **1.0** durante la hora siguiente **y** pasaron al menos **2 h** desde la subida. Así no oscila.
- **Disparador 2 (plan del día):** un único mensaje, a la hora configurable (por defecto 09:00). Lista las zonas y horas pico con ratio histórico a tarifa base > 1.2 y sugiere X→Y con la fórmula de siempre. Es la regla operativa del hallazgo de P4/P5: 348 de 513 horas saturadas fueron picos secos sin recargo. Se mide en el backtest frente a las mismas horas con recargo.
- **Disparador 4 (volver a la base):** "BAJAR de Y a X desde las HH · ahorro estimado ~N MXN/h". El ahorro es (Y − X) × pedidos proyectados. Exige un mínimo de 3 pedidos proyectados.
- **Disparador 3, solo en el simulador.** Y parte de la tarifa **vigente**, porque los repartidores observados ya responden a ella: Y = tarifa_vigente + (pedidos ÷ 1.2 − repartidores_obs) ÷ (k × repartidores_base). Se acota a [X + 5, 97]. Exige un mínimo de 3 pedidos.

### Compatibilidad con lo evaluado

- La salida 2c no cambia: `test_salida_2c_fija` la protege.
- El mensaje de Telegram mantiene sus 6 líneas; solo cambian el ícono y el verbo (SUBIR / BAJAR).
- La justificación de 1 página **no cambia**. El motor de balance se documenta en `docs/demo/arquitectura_demo.md`.
- **Fatiga de alertas:** el disparador 2 son 1 mensaje al día. El 4 cierra eventos que ya existían, así que no suma alertas nuevas de riesgo.

### Validación (`demo/`, no `backtest.py`)

- **Disparador 2:** % de horas pico a tarifa base con ratio > 1.2 y > 1.8, frente a las mismas horas con recargo, con su n.
- **Disparador 4:** en las horas posteriores a cada evento alertado, cuántas habrían quedado > 1.2 o > 1.8 al bajar, según k, y el ahorro total.
- **Las cifras se citan con su n.** "15 % menos repartidores → 88 % saturadas" (n=69) es casi aritmética: 1.71 ÷ 0.85 ≈ 2.0. Se presenta así, no como hallazgo. La de "más pedidos" (n=6) no se usa.

### Tiempo de entrega

No se modela:
- no está en el dataset, que es horario;
- ya está dentro del ratio;
- el margen de 30 min ("programar antes de") cubre la conexión de los repartidores.

El simulador **no** muestra una "espera estimada": sería una cifra sin dato.

### En el simulador

Por zona se pueden mover:
- lluvia a +1, +2 y +3 h;
- repartidores (−50 % a +30 %) y pedidos (−30 % a +50 %), **solo para la hora en curso** (5.4);
- recargo (quitar o poner).

El motor reacciona con los disparadores 1, 2 y 4, y con el 3 rotulado como monitoreo.

## 6. Pruebas

Todas corren sin red:
- **Núcleo:**
  - la misma semilla da el mismo mundo;
  - una decisión cambia el resultado solo desde `aplicar_desde`;
  - el contrafactual usa el mismo ruido;
  - con muchos datos, la actualización bayesiana converge al valor del mundo.
- **Bot:** con un `http_post` falso:
  - un callback aprueba una vez;
  - una segunda pulsación se rechaza;
  - una zona asignada rechaza a otra persona.
- **Aislamiento:** una simulación completa más Ciudad B no cambian ningún archivo de `modulo1_diagnostico/data/`, `modulo2_motor_alertas/data/` ni `modulo3_agente_telegram/data/` (se compara su hash antes y después).
- **Servidor:**
  - `/api/estado` responde;
  - las acciones de presentador sin clave devuelven 403.

## 7. Documentación

- **`docs/demo/arquitectura_demo.md`:**
  - componentes;
  - diagrama de secuencia de una ronda;
  - modelo del mundo y matemáticas del aprendizaje, con ecuaciones;
  - seguridad;
  - cómo correr con Docker o sin él, y con ngrok;
  - guion de prueba para el evaluador;
  - problemas comunes.
- **`docs/demo/arquitectura_demo.pdf`:** la misma explicación, con **capturas reales** del panel (Simulación, una decisión, resultado, Qué aprendió, Ciudad B, Módulos) y de los mensajes en Telegram. Las capturas del panel se toman con Edge sin interfaz; las de Telegram, a mano.
- **README principal:** una sección "Demo en vivo" con los tres comandos.

## 8. Qué queda a criterio de quien construye

- Estilos visuales del panel, dentro de una línea neutra, legible y accesible.
- La forma del mapa: SVG desde los polígonos, simplificados.
- Los nombres internos de las funciones.
- Los escenarios precargados. Mínimo:
  - tormenta en pico;
  - frente por el sur;
  - pronóstico que se cae;
  - lluvia larga (para mostrar la memoria).

## 9. Orden de construcción

0. *(Cancelado por decisión del usuario: el Módulo 2 no se amplía. El motor de balance se construye dentro del simulador, en el paso 1.)*
1. Núcleo: mundo, simulación y aprendizaje, con pruebas.
2. Servidor y panel básico.
3. Bot con botones.
4. Ciudad B.
5. Integrar la herramienta de análisis (Bloque 2).
6. Docker.
7. Documentación, capturas y PDF.
8. Ensayo de la demo completa con el grupo real, con confirmación del presentador antes del primer envío.
9. Revisión final del contradictor y del validador de cumplimiento sobre todo el repositorio, la presentación y la demo.
