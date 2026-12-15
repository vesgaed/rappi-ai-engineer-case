# Módulo 3 — Agente AI con notificaciones Telegram (40%)

> Pendiente. Consume la salida estructurada del Módulo 2.

## Flujo
Forecast → Motor (Módulo 2) + patrones históricos → LLM (redacta el mensaje) → Telegram (Operations Manager)

## El mensaje debe incluir (legible en 10 segundos)
- Zona y nivel de riesgo (bajo / medio / alto / crítico).
- Qué se espera que pase, según eventos históricos similares.
- Acción concreta con número: "subir earnings de X a Y MXN".
- Ventana de tiempo para actuar.
- Zonas secundarias.

## Entregables
- Agente funcional que envía mensajes reales a un canal de Telegram (demo en vivo).
- Configuración del bot en el README principal y costo estimado por alerta.

## Preguntas de arquitectura (Q&A)
- Falsos positivos (lluvia pronosticada que no llega).
- Alert fatigue.
- Escalar a otras ciudades.

## Bonus
- Memoria: no reenviar la misma alerta por zona dentro de una ventana configurable.
- Nivel de alerta por zona según la sensibilidad del Módulo 1.
- Resumen diario: eventos ocurridos e impacto real vs. proyectado.
