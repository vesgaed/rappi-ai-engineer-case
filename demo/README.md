# Demo en vivo · simulador de operación con lluvia

> **Adicional al caso.** Los entregables evaluados son los Módulos 1, 2 y 3. Este simulador no cambia ninguno:
> **importa** el motor (`reglas.evaluar_pronostico`, `evaluar_deduplicacion`) y la redacción del agente
> (`redactar_frases`, `renderizar_mensaje`, `validar_frases`) tal como se entregan. Sirve para que cualquiera
> decida sobre las zonas durante una tarde de lluvia simulada y vea qué habría pasado con su decisión y sin ella.

Arquitectura, modelo del mundo y matemáticas del aprendizaje: [`docs/demo/arquitectura_demo.md`](../docs/demo/arquitectura_demo.md).

## Arrancar

Desde `repository/`, con el entorno del README principal:

```bash
python demo/servidor.py                    # http://127.0.0.1:8080, solo panel
python demo/servidor.py --telegram         # además, tarjetas con botones en el grupo de TELEGRAM_CHAT_ID
python demo/servidor.py --escenario frente_sur --semilla 11 --sin-llm
```

O con Docker (no hace falta Python):

```bash
docker compose up --build                  # http://localhost:8080
DEMO_TELEGRAM=1 docker compose up          # con Telegram (en PowerShell: $env:DEMO_TELEGRAM=1; docker compose up)
```

Requiere Docker Compose 2.24 o posterior. La imagen no copia el `.env`; `docker compose` lo pasa como variables de entorno si existe.

**Presentador.** Sin `DEMO_CLAVE` en el `.env` (lo normal al presentar desde tu equipo), quien abre el panel lo controla.
Si vas a compartir el panel por internet (ngrok), define `DEMO_CLAVE` (mínimo 10 caracteres): entonces solo
`?clave=<DEMO_CLAVE>` controla y los demás participan con su nombre.

**Compartir con el evaluador (ngrok).** En el equipo anfitrión, no en el contenedor:

```bash
ngrok config add-authtoken <tu token de https://dashboard.ngrok.com>   # una sola vez
ngrok http 8080                                                          # comparte la URL https://… que muestra
```

## Demo guiada (la pestaña que abre por defecto)

Una zona a la vez y tres clics, con la respuesta al caso al lado:

1. **🌧 Lanzar tormenta:** 8 mm/h en 2 horas. El motor la evalúa al momento; la tarjeta "de X a Y MXN" llega al panel y al grupo.
2. **✅ Aprobar** (o **No actuar**), en el panel o en Telegram.
3. **⏩ Siguiente hora:** el mundo resuelve la hora con la decisión y sin ella.

Muestra la **balanza** (pedidos frente a lo que la flota atiende sin saturarse, ratio 1.2) con y sin la decisión, el
**gráfico del día** (ratio por hora sobre las franjas sano, tensión y saturado, lluvia y horas con pago) y, a la derecha,
qué responde cada paso: P1, P2 y P3, el motor (Módulo 2 con P5), el mensaje (Módulo 3), el resultado (P4) y las preguntas
de arquitectura. **🌦 Pronóstico que no llega** muestra un falso positivo: a 3 h solo vigila y, si no se confirma, no gasta.

## Cómo probarlo (evaluador, 5 minutos)

1. Abre la URL, escribe tu nombre y pulsa **Entrar**.
2. Cuando el motor vea riesgo, aparece una tarjeta por zona (máximo 3; el resto en un consolidado), igual a la que llega a
   Telegram. Hay 30 s para decidir: al pasar la hora, lo que nadie decidió queda como "no actuó".
3. Pulsa **Aprobar** o **No actuar**. En la hora siguiente verás el resultado dos veces: con tu decisión y si nadie hubiera
   actuado, con el mismo azar. Si el presentador lo habilita, también puedes **inyectar lluvia** en una zona.
4. Al terminar, la **revelación** muestra lo que el mundo tenía oculto, lo que el sistema creía y cuánto bajó su incertidumbre (en una tarde, cada zona ve una tormenta: el aprendizaje acumulado se ve en Ciudad B).
5. Pestañas **Módulos** (herramienta del Módulo 1, salida 2c, guardrail en vivo), **Ciudad B** (escalamiento) y
   **Cómo funciona**.

En el grupo de Telegram los botones hacen lo mismo. La primera pulsación gana; si una zona está asignada a otra persona, el
bot responde "Esta zona la decide …".

## Controles del presentador

| Control | Qué hace |
|---|---|
| ▶ / ⏸ / ×2 | Reloj: una hora simulada cada 30 s (15 s en ×2). No espera decisiones: lo pendiente queda como "no actuó" |
| ⏭ Saltar | Pasa a la hora siguiente; lo pendiente queda como "no actuó" |
| ⏹ Terminar | Cierra la simulación y muestra marcador y revelación |
| Escenario + semilla + 🔁 | Reinicia. Misma semilla, mismo mundo |
| Pronóstico a 3 h | Fuerza que la lluvia anunciada a 3 h llegue o se caiga (por defecto lo decide el mundo) |
| Inyección / LLM | Habilita que participantes inyecten lluvia (1 vez cada 30 s para toda la sala); redacción con LLM de los mensajes de Telegram (tope 30 por sesión) |
| Asignar | Da zonas a un participante, o toda la ciudad |
| Choque | Baja o sube repartidores o pedidos de una zona, solo la hora siguiente |
| 📲 Enviar ejemplo a Telegram | Ejecuta el agente del Módulo 3 con una tormenta simulada (`--demo --enviar --limpiar-memoria`): llegan al grupo 3 alertas redactadas y un resumen, marcados `[SIMULACIÓN]` |
| Enviar con el clima REAL | Ejecuta el agente del Módulo 3 con el clima de ahora: `--enviar --confirmar-sin-riesgo --sin-memoria`. No es simulación; si no llueve, llega "sin riesgo" |

Escenarios: `tormenta_pico`, `frente_sur` (las tres primeras horas son las del Módulo 2), `pronostico_se_cae`,
`lluvia_larga` y `libre` (ciudad seca; la lluvia la pones tú).

## Pruebas

```bash
python -m pytest -q demo/tests        # 30 pruebas sin red: mundo, decisiones, pagos, aprendizaje, Ciudad B, bot, servidor, demo guiada, aislamiento
```

## Problemas comunes

| Síntoma | Causa y solución |
|---|---|
| "Telegram: otro proceso lee este bot (409)" | Dos lectores de `getUpdates`. Cierra otra demo o un `--verificar-telegram` en curso |
| Las tarjetas no llegan al grupo | Arrancaste sin `--telegram`, o falta `TELEGRAM_CHAT_ID`. El panel sigue funcionando |
| "Redacción: plantilla" | No hay `ANTHROPIC_API_KEY`, se apagó el LLM o se llegó al tope de 30. Las cifras no cambian |
| Puerto 8080 ocupado | `python demo/servidor.py --puerto 8090` (con Docker, cambia `ports` en `docker-compose.yml`) |
| La herramienta del Módulo 1 no carga | Regenérala: `python demo/herramienta_analisis/construir.py` |
