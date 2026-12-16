# Módulo 3 — Agente AI con notificaciones Telegram (40%)

> Implementado con arquitectura **Functional Core, Imperative Shell**, LLM vía API de Anthropic (`claude-opus-5-5` por defecto; el adaptador también acepta `ollama` en local), *guardrail* numérico, respaldo determinista, memoria anti-duplicados, consolidación *anti-alert-fatigue* y resumen diario automático.

## Componentes
- `src/config.py`: configuración inmutable desde `.env` / entorno con auto-detección de proveedor LLM.
- `src/modelos.py`: entidades inmutables (`@dataclass(frozen=True)`).
- `src/prompts.py`: *prompts* optimizados para lectura en **10 segundos** + `validar_mensaje_alerta()` (guardrail que impide alterar cifras `X`, `Y` o usar lenguaje vago) + plantillas deterministas de respaldo.
- `src/llm.py`: adaptador HTTP multi-proveedor sin dependencias externas, estimación de costo USD y degradación automática.
- `src/telegram_client.py`: envío real a Telegram Bot API + `--verificar-telegram` (`getMe` / `getUpdates`).
- `src/memoria_y_resumen.py`: memoria por zona (`3h`), consolidación anti-fatiga (Top 3 individuales + 1 consolidado) y resumen diario real vs. proyectado.
- `agente.py`: orquestador CLI end-to-end.

## Cómo configurar Telegram para la demo en vivo (2 minutos)
1. En Telegram, abre `@BotFather`, envía `/newbot` y copia el **token** en `TELEGRAM_BOT_TOKEN` dentro de `repository/.env`.
2. Envía un mensaje cualquiera a tu bot (o agrégalo a un canal/grupo como administrador).
3. Ejecuta desde `repository/` para detectar automáticamente tu `chat_id`:
   ```bash
   python modulo3_agente_telegram/agente.py --verificar-telegram
   ```
4. Copia el `chat_id` en `TELEGRAM_CHAT_ID` dentro de `repository/.env`.
5. Para usar el **LLM 100% en local ($0 USD)** con Ollama:
   ```bash
   ollama pull qwen2.5:3b
   python modulo3_agente_telegram/agente.py --verificar-llm
   ```
   *(Opcional: si prefieres un proveedor cloud, coloca tu `LLM_API_KEY` de Gemini/OpenAI/Anthropic/Groq en `.env`).*

## Cómo ejecutar (desde `repository/`)
```bash
# Vista previa local sin enviar a Telegram
python modulo3_agente_telegram/agente.py --demo --dry-run --limpiar-memoria

# Demo en vivo enviando mensajes reales a Telegram (requiere .env completo)
python modulo3_agente_telegram/agente.py --demo --limpiar-memoria

# Flujo completo en tiempo real (Open-Meteo -> Motor -> LLM -> Telegram)
python modulo3_agente_telegram/agente.py

# Backtesting de tormenta histórica con consolidación anti-fatiga
python modulo3_agente_telegram/agente.py --fecha-historica "2024-03-08 11:00" --dry-run --sin-memoria

# Bonus: resumen diario real vs. proyectado
python modulo3_agente_telegram/agente.py --resumen-diario "2024-03-08" --dry-run

# Simulación de escenarios o lluvia personalizada
python modulo3_agente_telegram/agente.py --escenario tormenta_pico --dry-run --sin-memoria
python modulo3_agente_telegram/agente.py --hora-ref "2026-12-15 11:00" --lluvia "Santiago=5.4,7.2,6.1" --dry-run --sin-memoria

# Consola de gestión y ciclo operacional completo (5 etapas)
python simulador_operacion.py estado
python simulador_operacion.py ciclo --dry-run --sin-llm

# Interfaz visual web (mapa WKT + simulación + feed Telegram)
python interfaz_web.py --abrir
```
