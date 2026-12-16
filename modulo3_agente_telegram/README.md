# Módulo 3: Agente AI con notificaciones Telegram

El agente toma las alertas del Módulo 2, las redacta en lenguaje natural y las envía a Telegram. Un Operations Manager debe poder leer cada mensaje en 10 segundos y saber qué hacer.

```
Open-Meteo (pronóstico 3 h, mapeado a las 14 zonas con los polígonos)
   ↓
Motor del Módulo 2: riesgo, ratio proyectado y monto de X a Y MXN
   ↓
Memoria: no repite una zona mientras su evento siga activo, salvo escalamiento
   ↓
LLM: redacta dos frases; un guardrail las valida
   ↓
Telegram: 3 mensajes individuales + 1 consolidado
```

## El mensaje

Salida real de `python modulo3_agente_telegram/agente.py --demo`, redactada con `claude-sonnet-5-5` (con `claude-haiku-5-5`, el modelo por defecto, sale el mismo formato):

```
[SIMULACIÓN]
🚨 SANTIAGO · Riesgo CRÍTICO
🌧️ 8.2 mm/h a las 13:00 · ~4.0 pedidos por repartidor (saturación > 1.8)
📉 En lluvias parecidas aquí se desconectó 45% de repartidores, los pedidos subieron 26% y 78% de esas horas terminaron saturadas.
✅ SUBIR earnings de 56 a 97 MXN (tope histórico, deja ~1.3) desde las 12:00 · programar antes de las 11:30
💡 Sin actuar, 11 de los 16 pedidos de la hora superan la capacidad sana y esos clientes esperarán más.
👀 Vigilar: Carretera Nacional, Santa Catarina
```

Cómo cumple cada elemento que pide el caso:

| Lo que pide el caso | Línea del mensaje |
|---|---|
| Zona y nivel de riesgo | 🚨 |
| Qué se espera, según eventos históricos similares | 📉 (lo redacta el LLM con los datos del Módulo 1) |
| Acción con número: "subir earnings de X a Y MXN" | ✅ |
| Ventana para actuar antes de la saturación | ✅ ("desde las 12:00 · programar antes de las 11:30") |
| Zonas secundarias | 👀 |

**Lectura en 10 segundos:** el mensaje tiene 6 líneas, como máximo 60 palabras, y la acción va en la línea 4. Una prueba automática lo verifica.

**Pre-alerta:** cuando el riesgo está a 3 h, la acción cambia a "⏸️ NO subir aún: mantener X MXN. Si a las HH:MM sigue el pronóstico, subir a Y MXN". Así un pronóstico que no llega no cuesta dinero.

## Diseño: el código escribe las cifras y el LLM solo redacta

El LLM nunca escribe los montos, las horas ni la zona. Escribe solo dos frases, en JSON con un esquema fijo:
- `que_esperar`: qué pasó en lluvias parecidas, con los datos del Módulo 1.
- `por_que_actuar`: qué se pierde si nadie actúa.

El código arma el resto del mensaje con las cifras del motor.

**El guardrail (`validar_frases`) rechaza una frase si:**
- usa un número que no está en los datos de la alerta;
- nombra otra zona;
- es vaga ("considerar", "posible");
- usa un verbo de gasto en una pre-alerta;
- pasa el límite de palabras.

**Si rechaza:** se hace un reintento enviando los motivos del rechazo. Si vuelve a fallar, se usa una plantilla determinista. Si el LLM no responde, también. El mensaje siempre sale y nunca lleva una cifra inventada.

## Costo y latencia medidos (por alerta)

Medido con 4 alertas reales de la demo (`tormenta_pico`):
- ~1,000 tokens de entrada;
- ~120 tokens de salida;
- `effort: low`.

| Modelo (`LLM_MODEL`) | Costo por alerta | Latencia mediana | Pasó el guardrail |
|---|---|---|---|
| `claude-haiku-5-5` (predeterminado) | ~$0.0002 USD | 1.6 s | 4 de 4 |
| `claude-sonnet-5-5` | ~$0.003 USD | 1.9 s | 4 de 4 |
| `claude-opus-5-5` | ~$0.006 USD | 2.2 s | 4 de 4 |

**Por qué Haiku:** la tarea de la IA es corta (dos frases en un JSON fijo) y las cifras no las escribe ella: el guardrail revisa cada número. Los tres modelos pasaron 4 de 4; Haiku es el más rápido y cuesta ~15 veces menos que Sonnet.

**Un ciclo completo** (3 mensajes con LLM y un consolidado por plantilla) cuesta ~$0.0006 USD con Haiku.

**Un día de tormenta como el 8 de marzo** (42 alertas) cuesta ~$0.01 USD con Haiku (~$0.13 con Sonnet).

**Ollama en local** no tiene costo de API, pero en un portátil sin GPU tarda decenas de segundos por alerta.

Cada envío registra en el log los tokens, la latencia y el costo estimado: `logs/agente_telegram.jsonl`.

## Configuración

Copia `.env.example` como `.env`, en la carpeta `repository/`, y completa:

| Variable | Para qué |
|---|---|
| `ANTHROPIC_API_KEY` | API de Anthropic. Sin ella, el agente redacta con plantilla. |
| `LLM_MODEL` | Opcional: `claude-haiku-5-5` (por defecto), `claude-sonnet-5-5` o `claude-opus-5-5`. |
| `TELEGRAM_BOT_TOKEN` | Token de @BotFather, con la forma `<número>:<clave>`. |
| `TELEGRAM_CHAT_ID` | Chat, grupo o canal donde llegan las alertas. |
| `ALERT_COOLDOWN_HOURS` | Ventana de memoria (por defecto 3 h). |
| `MAX_INDIVIDUAL_ALERTS` | Mensajes individuales por ciclo (por defecto 3); el resto va al consolidado. |

**Alternativa local:**

```
LLM_PROVIDER=ollama
LLM_MODEL=qwen2.5:3b
OLLAMA_HOST=http://127.0.0.1:11434
```

Antes, descarga el modelo con `ollama pull qwen2.5:3b`.

### Bot de Telegram para la demo (2 minutos)

1. En Telegram, abre @BotFather, envía `/newbot` y copia el token completo en `TELEGRAM_BOT_TOKEN`.
2. Escríbele al bot cualquier mensaje. Si prefieres un grupo, agrega el bot al grupo y escribe ahí. Si es un canal, agrega el bot como administrador.
3. Desde `repository/`, ejecuta `python modulo3_agente_telegram/agente.py --verificar-telegram`. La salida lista los chats con su `chat_id`.
4. Copia ese número en `TELEGRAM_CHAT_ID`.
5. Comprueba el LLM: `python modulo3_agente_telegram/agente.py --verificar-llm`.

## Cómo ejecutar (desde `repository/`)

**Sin `--enviar`, nada se envía a Telegram:** se imprime la vista previa.

```bash
# Tormenta simulada: vista previa y luego envío real
python modulo3_agente_telegram/agente.py --demo
python modulo3_agente_telegram/agente.py --demo --enviar --limpiar-memoria

# Clima real de ahora; si no hay riesgo, envía "sin riesgo"
python modulo3_agente_telegram/agente.py --enviar --confirmar-sin-riesgo

# Monitoreo continuo cada 15 min (Ctrl+C para salir)
python modulo3_agente_telegram/agente.py --cada-min 15 --enviar

# Lluvia manual por zona para t+1, t+2 y t+3
python modulo3_agente_telegram/agente.py --hora-ref "2026-12-15 11:00" --lluvia "Santiago=5.4,7.2,6.1"

# Reproducir una hora de una tormenta real del dataset
python modulo3_agente_telegram/agente.py --fecha-historica "2024-03-08 11:00" --sin-memoria

# Bonus: resumen diario real vs. proyectado
python modulo3_agente_telegram/agente.py --resumen-diario 2024-03-08

# Pruebas
python -m pytest modulo3_agente_telegram/tests -q
```

Otras opciones útiles:
- `--sin-llm`: redacta solo con plantilla.
- `--json`: salida completa en JSON.

**La simulación no se mezcla con la operación real:**
- usa su propia memoria (`data/memoria_simulacion.json`), separada de la real (`data/memoria_vivo.json`);
- sus mensajes llevan la marca `[SIMULACIÓN]`.

## Bonus implementados

- **Memoria del agente.** No reenvía la alerta de una zona mientras su evento siga activo. La ventana de `ALERT_COOLDOWN_HOURS` se cuenta desde la última detección. Solo vuelve a avisar si hay escalamiento: sube el nivel, una pre-alerta pasa a acción inmediata o Y sube ≥ 8 MXN. Solo se recuerda lo que Telegram confirmó: si un envío falla, la próxima corrida lo reintenta.
- **Nivel diferenciado por zona.** El umbral de lluvia depende de la sensibilidad del Módulo 1 y de la franja horaria. Una zona Crítica con ≥ 2 mm/h fuera de hora pico sube como mínimo a ALTO.
- **Resumen diario real vs. proyectado.** Reproduce el día hora por hora con el motor y la memoria, y lo compara con el ratio real. El 8 de marzo:
  - 42 alertas;
  - 42 de las 47 horas-zona saturadas fueron anticipadas;
  - 0 alertas en horas sin problema real;
  - error medio de 0.46.

## Preguntas de arquitectura

- **Falsos positivos (lluvia que no llega).** La hora 3 es una pre-alerta sin gasto, que se confirma a 1 h. El pago rige solo desde la hora de la lluvia. Si el pronóstico se cae, no se gastó nada.
- **Alert fatigue.**
  - Una zona no se repite mientras dure su evento, salvo escalamiento.
  - Llegan como máximo 3 mensajes individuales y 1 consolidado por ciclo.
  - El umbral de alerta es 1.5: menos alertas con la misma detección.
- **Escalar a otras ciudades.** El motor recibe tablas por zona (base, sensibilidad, k) y polígonos; agregar una ciudad es agregar sus tablas. Una ciudad sin historia arranca con los valores de Monterrey y se calibra con sus propios eventos. La herramienta de demostración lo muestra con datos simulados de una "Ciudad B".

Más detalle en `docs/arquitectura_y_modelo_datos.md` §7.

## Archivos

| Archivo | Qué hace |
|---|---|
| `agente.py` | Orquestador y CLI. |
| `src/config.py` | Lee `.env` y elige el proveedor (Anthropic u Ollama). |
| `src/prompts.py` | Prompt, esquema JSON, guardrail, plantillas y armado del mensaje. |
| `src/llm.py` | Llamada HTTP al LLM: reintentos, costo y respaldo por plantilla. |
| `src/telegram_client.py` | Envío con la Telegram Bot API y `--verificar-telegram`. |
| `src/memoria_y_resumen.py` | Memoria por zona, consolidación y resumen diario. |
| `src/modelos_agente.py` | Estructuras de datos inmutables. |
| `tests/test_agente.py` | 17 pruebas, entre ellas las de los mensajes falsos que el guardrail debe rechazar. |
