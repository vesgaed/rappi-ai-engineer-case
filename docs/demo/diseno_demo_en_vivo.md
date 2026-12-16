# Diseño: demo en vivo y simulador de operación

**Estado:** propuesta para aprobación · 15 de diciembre de 2026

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
- **Confiabilidad del pronóstico a 3 h:** valor oculto entre 0.6 y 0.9. Es la probabilidad de que la lluvia anunciada llegue. El presentador puede forzarla con "llega" o "se cae".

**Resultado de cada hora.** Usa **la misma fórmula que el motor**, Δrt = (1+Δzona)(1+Δtramo)/(1+Δmedia) − 1, con el Δzona del mundo en lugar del estimado:
- pedidos = base × (1 + Δ pedidos por tramo) × ruido;
- repartidores = base × (1 + Δrt + k_mundo × extra) × ruido.

El ruido es lognormal. Su desviación es la de los residuos del backtest del Módulo 2, también calculada en solo lectura al arrancar.

Así, lo que se aprende (Δzona y k) es exactamente lo que consume `evaluar_pronostico`, y la revelación compara el mismo parámetro. *(Decisión de quien construye.)*

**El mundo nunca usa los parámetros que cree el sistema.** Sin esa separación, el aprendizaje sería circular.

### 5.5 Aprendizaje

Es una actualización bayesiana normal-normal, para cada parámetro por separado:
- **A priori:** media del Módulo 1; varianza a partir del ancho de su IC.
- **Cada hora observada:** se agrega un dato con su varianza de ruido.
- **Estimación nueva:** promedio ponderado por precisión entre lo que se creía y lo observado.

Qué aprende:
- Δ flota por zona, en horas con lluvia;
- k, solo en horas con pago extra;
- confiabilidad del pronóstico a 3 h (Beta-Binomial: llegó o no llegó). **Solo se informa:** aparece en "Qué aprendió" y en el texto de la pre-alerta ("los pronósticos a 3 h llegaron 7 de 10 veces"). No cambia las decisiones del motor, para no modificar la regla que se evalúa. *(Decisión de quien construye.)*

**Panel "Qué aprendió el sistema":** por parámetro, muestra el valor inicial, el valor actual y su intervalo. El valor real se muestra solo en la revelación.

### 5.6 Ciudad B (escalamiento, datos simulados)

Una pestaña propia, titulada **"Escalamiento a otras ciudades · demostración con datos simulados"**:
- "Ciudad B" usa las mismas 14 formas de zona, con otros parámetros ocultos y otra semilla.
- Corre N tormentas simuladas en segundos, sin Telegram ni LLM.
- Un gráfico compara, tormenta a tormenta, el error de estimación en dos casos:
  1. **arrancando con los valores de Monterrey;**
  2. **arrancando sin información.**
- Un texto explica que, a escala, las ciudades con pocos datos se apoyan en el promedio de las demás.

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

**Actualización:** el navegador consulta `/api/estado` cada segundo. No hay WebSockets.

**Mensajes simulados:** el feed muestra lo mismo que se envía a Telegram, con la marca `[SIMULACIÓN]`.

### 5.8 Telegram

- **Bot y destino.** El bot existente (`TELEGRAM_BOT_TOKEN`) escribe en el **grupo** indicado en `TELEGRAM_CHAT_ID`. El presentador cambia ese valor del chat privado al grupo.
- **Long polling.** Usa `getUpdates` con `timeout=25` en un hilo propio. Procesa `callback_query` (botones), `/start` y la entrada al grupo.
- **Respuestas y ediciones.** Responde a cada callback con `answerCallbackQuery` y edita el mensaje con `editMessageText`.
- **Límites de envío.** Respeta el límite de Telegram: ~20 mensajes por minuto en grupos, con una cola y una pausa entre envíos.
- **Si Telegram no responde,** la demo sigue en el panel y se avisa en pantalla.
- **Marca en Telegram.** Todos los mensajes de la simulación llevan `[SIMULACIÓN]`, también en Telegram. Es lo que ya hace `renderizar_mensaje` con `simulacion=True`.
- **Envío real.** El botón del presentador "Enviar alerta real con clima de ahora" ejecuta el agente del Módulo 3 con `--enviar --confirmar-sin-riesgo`. Así siempre sale un mensaje: si no llueve, "sin riesgo". Es la operación real y usa la memoria real (`memoria_vivo.json`), a propósito. La prueba de aislamiento cubre solo la simulación y Ciudad B, no este botón. *(Decisión de quien construye.)*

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

1. Núcleo: mundo, simulación y aprendizaje, con pruebas.
2. Servidor y panel básico.
3. Bot con botones.
4. Ciudad B.
5. Integrar la herramienta de análisis (Bloque 2).
6. Docker.
7. Documentación, capturas y PDF.
8. Ensayo de la demo completa con el grupo real, con confirmación del presentador antes del primer envío.
