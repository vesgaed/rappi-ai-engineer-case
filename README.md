# Rappi · Sistema de Alertas Operacionales con AI (Monterrey)

Caso técnico AI Engineer: detectar con anticipación cuándo la lluvia va a desbalancear la operación (pedidos vs. repartidores) y enviar alertas accionables a Telegram.

| Módulo | Peso | Qué resuelve | Estado |
|---|---|---|---|
| 1. Diagnóstico operacional | 25% | P1–P5 sobre 30 días de datos horarios de 14 zonas | 🟢 Completado (ETL + P1–P5 + resumen PDF + tablas puente) |
| 2. Motor de alertas con API de clima | 35% | Forecast de lluvia → riesgo por zona → incentivo recomendado | 🟢 Completado (`motor.py` + Open-Meteo + backtest + justificación) |
| 3. Agente AI + Telegram | 40% | LLM redacta la alerta y la envía a Telegram | 🟢 Completado (`agente.py` + Anthropic/Ollama + guardrail + memoria + Telegram) |

## Documentos para leer

En este orden, si solo hay 15 minutos:

| # | Documento | Qué contiene |
|---|---|---|
| 1 | [Presentación (PDF, 21 diapositivas)](docs/presentacion/presentacion_caso_ai_engineer.pdf) | El caso completo: problema, P1–P5, motor, dinero, demo, agente, arquitectura, decisiones y limitaciones |
| 2 | [Resumen de hallazgos, Módulo 1 (PDF, 1 página)](modulo1_diagnostico/resumen_hallazgos.pdf) | Respuesta cuantificada a P1–P5 |
| 3 | [Justificación de umbrales, Módulo 2 (PDF, 1 página)](modulo2_motor_alertas/justificacion_umbrales.pdf) | Cuándo alertar, cuánto pagar y cómo se validó |
| 4 | [Agente y Telegram, Módulo 3](modulo3_agente_telegram/README.md) | Mensaje, uso del LLM con revisión de cifras, costo y configuración del bot |
| 5 | [Arquitectura y modelo de datos](docs/arquitectura_y_modelo_datos.md) | Flujo entre módulos, modelo de datos y las tres preguntas de arquitectura del caso |

Para profundizar: el [informe completo del Módulo 1](modulo1_diagnostico/informe_hallazgos_completo.pdf), los notebooks
de `modulo1_diagnostico/` y, como adicional, la [arquitectura del simulador en vivo](docs/demo/arquitectura_demo.pdf).

## Estructura

Sigue la estructura sugerida por el caso: un directorio por módulo y este README.

```
rappi-case/
├── modulo1_diagnostico/              # Notebook + visualizaciones
│   ├── 01_proceso_etl.ipynb          # evidencia del ETL y calidad de datos
│   ├── 02_diagnostico_p1_p5.ipynb    # análisis P1–P5
│   ├── resumen_hallazgos.pdf         # entregable ejecutivo de 1 página (PDF)
│   ├── resumen_hallazgos.md          # versión Markdown del resumen ejecutivo
│   ├── informe_hallazgos_completo.pdf # informe extendido ilustrado con gráficos y tablas (PDF)
│   ├── informe_hallazgos_completo.md  # versión Markdown del informe extendido ilustrado
│   ├── figuras/                      # gráficos de cada hallazgo
│   ├── data/
│   │   ├── raw/                      # 3 CSV originales del caso (copias idénticas, sin editar)
│   │   ├── processed/                # salida del ETL
│   │   └── insights/                 # tablas que el Módulo 1 entrega al Módulo 2
│   ├── src/
│   │   ├── etl.py                    # extraer → normalizar → validar → transformar → cargar
│   │   ├── metricas.py               # definiciones compartidas (ratio agregado, base seca, prima, eventos de lluvia)
│   │   └── zonas.py                  # coordenada (lat, lon) → zona operacional (también la usa el Módulo 2)
│   └── tests/                        # python -m pytest -q
├── modulo2_motor_alertas/            # Motor de decisión con Open-Meteo
│   ├── motor.py                      # Script ejecutable + salida JSON para Módulo 3
│   ├── backtest.py                   # Validación dejando un evento fuera + comparación con reglas simples
│   ├── justificacion_umbrales.pdf    # Entregable ejecutivo de 1 página (PDF)
│   ├── justificacion_umbrales.md     # Versión Markdown de la justificación de umbrales
│   ├── src/                          # clima.py, reglas.py, deduplicacion.py
│   └── tests/                        # tests unitarios y backtesting del motor
├── docs/
│   ├── presentacion/                 # Presentación del caso en PDF (21 diapositivas)
│   ├── arquitectura_y_modelo_datos.md # Arquitectura funcional, ERD y preguntas de arquitectura del caso
│   └── demo/                         # Adicional: arquitectura de la demo en vivo (MD + PDF con capturas)
├── modulo3_agente_telegram/          # Agente AI + integración Telegram
│   ├── agente.py                     # Orquestador CLI end-to-end
│   ├── src/                          # config, modelos_agente, prompts, llm, telegram_client, memoria_y_resumen
│   └── tests/                        # tests unitarios y flujo end-to-end offline
├── demo/                             # Adicional: simulador en vivo (panel web + bot de Telegram); importa los 3 módulos sin cambiarlos
├── docker-compose.yml                # Levanta la demo: docker compose up
├── README.md                         # Instrucciones de reproducción
├── requirements.txt                  # dependencias
└── .env.example                      # variables de entorno (placeholders)
```

## Cómo reproducir

Requisitos: Python 3.14 (la versión con la que se probó desde un clon limpio; las versiones de `requirements.txt` están fijadas para ella) y git.

```bash
# 1. Entorno
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS / Linux
pip install -r requirements.txt

# 2. ETL: genera modulo1_diagnostico/data/processed/ desde data/raw/
python modulo1_diagnostico/src/etl.py

# 3. Tests (84: 54 de los módulos + 30 de la demo adicional)
python -m pytest -q

# 4. Análisis: abrir los notebooks en orden (o ejecutarlos completos desde la terminal)
pip install jupyter
jupyter nbconvert --to notebook --execute --inplace modulo1_diagnostico/01_proceso_etl.ipynb
jupyter nbconvert --to notebook --execute --inplace modulo1_diagnostico/02_diagnostico_p1_p5.ipynb

# 5. Motor de alertas (Módulo 2)
python modulo2_motor_alertas/motor.py                 # en vivo (Open-Meteo)
python modulo2_motor_alertas/motor.py --demo          # escenario demostrativo
python modulo2_motor_alertas/motor.py --escenario frente_sur --limpiar-estado   # salida 2c del caso
#   (--limpiar-estado: sin él, una segunda corrida dentro de 3 h suprime las alertas ya emitidas, por diseño)
python modulo2_motor_alertas/backtest.py                        # validación del modelo

# 6. Agente AI + Telegram (Módulo 3). Sin --enviar solo muestra la vista previa.
python modulo3_agente_telegram/agente.py --verificar-llm                  # llamada mínima al LLM
python modulo3_agente_telegram/agente.py --verificar-telegram             # valida el bot y lista chat_id
python modulo3_agente_telegram/agente.py --demo                           # vista previa sin enviar
python modulo3_agente_telegram/agente.py --demo --enviar --limpiar-memoria  # envío real a Telegram
python modulo3_agente_telegram/agente.py --enviar --confirmar-sin-riesgo    # clima real de ahora
python modulo3_agente_telegram/agente.py --resumen-diario 2024-03-08      # bonus: real vs. proyectado
```

### Configurar el LLM (API de Anthropic) y Telegram
1. Copia `.env.example` como `.env` (en `repository/`) y completa `ANTHROPIC_API_KEY`, `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID`. El modelo por defecto es `claude-haiku-5-5`; se cambia con `LLM_MODEL` (`claude-sonnet-5-5` o `claude-opus-5-5`). Alternativa local: `LLM_PROVIDER=ollama`.
2. Verifica ambos servicios antes de la demo (la verificación del LLM hace una llamada mínima real):
   ```bash
   python modulo3_agente_telegram/agente.py --verificar-llm
   python modulo3_agente_telegram/agente.py --verificar-telegram
   ```
3. Sin key, o si la API falla, el agente envía la alerta redactada con plantilla (`--sin-llm` fuerza ese modo).

Variables de entorno (módulos 2 y 3): copiar `.env.example` a `.env` y completar. Crear el bot y obtener el `chat_id` toma 2 minutos: [Bot de Telegram para la demo](modulo3_agente_telegram/README.md#bot-de-telegram-para-la-demo-2-minutos).

### Demo en vivo (adicional, no es parte de los entregables)

Un simulador donde cualquiera decide sobre las zonas durante una tarde de lluvia simulada, desde un panel web o con botones
en Telegram, y ve qué pasó con su decisión frente a no actuar. Usa el motor y el agente tal como se entregan.

La pestaña **Demo guiada** recorre la respuesta al caso en una zona y tres clics: lanzar una tormenta, aprobar el pago y
avanzar la hora. Muestra la balanza de pedidos frente a la capacidad de la flota y el ratio con la decisión y sin ella.

```bash
python demo/servidor.py                 # http://127.0.0.1:8080
python demo/servidor.py --telegram --escenario libre   # la de la presentación: ciudad seca y tarjetas con botones en el grupo
docker compose up --build               # lo mismo sin instalar Python
```

Cómo probarla, controles y problemas comunes: [`demo/README.md`](demo/README.md). Arquitectura, mundo simulado y aprendizaje:
[`docs/demo/arquitectura_demo.pdf`](docs/demo/arquitectura_demo.pdf).

## Datos

Fuente: `rappi_delivery_case_data.xlsx` del caso (datos sintéticos). Las 3 hojas exportadas a CSV están en `modulo1_diagnostico/data/raw/` **tal cual** y constituyen la fuente de verdad reproducible para el ETL (versionado byte a byte en Git, tipado explícito y prevención frente al truncamiento a 32,767 caracteres de Excel, complementado con validación manual sobre el `.xlsx`); toda la limpieza la hace `etl.py`:

| Problema de origen | Cómo lo resuelve `modulo1_diagnostico/src/etl.py` |
|---|---|
| Coma decimal (`"54,4"`) en earnings, precipitación y coordenadas | `a_decimal()` |
| Columnas en mayúsculas; clave de zona como `ZONE` y `ZONE_NAME` | `snake_case()` + `renombrar()` |
| Todo llega como texto | `a_entero()`, `a_decimal()`, fechas con `pd.to_datetime` |
| Polígonos de Santiago y Carretera Nacional truncados a 32,767 caracteres (límite de celda de Excel) | Se reconstruyen y reparan con `make_valid`; su forma es **aproximada** |
| Centroide de Santiago fuera de su polígono reconstruido | `zonas.asignar_zona` asigna a la zona más cercana (máx. 2 km) |

El ETL **se detiene** si falla un control crítico (duplicados, vacíos, negativos, RT = 0, horas fuera de rango, zonas sin catálogo) o si algún centroide no se asigna a su zona.

## Decisiones y supuestos

- `urban_profile`, `terrain_profile`, `elevation_rel_m` y `road_access_type` son **supuestos del analista** derivados de `DESCRIPTION`, no datos del caso. La elevación es relativa al valle.
- Las bandas de ratio 0.5–0.9 ("Holgura") y 1.2–1.8 ("Alerta") son propias; las del caso son < 0.5, 0.9–1.2 y > 1.8.
- Las definiciones del análisis (ratio agregado, base seca, earnings de referencia, evento de lluvia) están en `modulo1_diagnostico/src/metricas.py` y en el glosario del notebook 02.

## Limitaciones (declaradas)

- **Datos sintéticos de un solo mes** (marzo 2024, 11 eventos de lluvia): los efectos por zona tienen intervalos amplios; los umbrales se recalibran con más meses.
- **La lluvia histórica se modela como causa, pero el pago extra se confunde con ella:** las horas lluviosas suelen pagar más, por eso el efecto de la lluvia se estima sobre una base comparable (ver `modulo1_diagnostico/informe_hallazgos_completo.md`, sesgo declarado).
- **El sistema no recibe datos en vivo de repartidores, pedidos ni de la tarifa vigente:** proyecta con el histórico por zona y hora más el pronóstico. En producción esas tres señales vendrían de la operación de Rappi.
- **Saturación en seco:** 348 de las 513 horas saturadas son horas pico sin recargo y sin lluvia. El motor de lluvia no las cubre; es un hallazgo y una recomendación del Módulo 1.
- **Polígonos de Santiago y Carretera Nacional** truncados en el origen y reconstruidos (forma aproximada).
- **Pronóstico:** Open-Meteo con desfase de −1 h asumido y una malla de 52 puntos; el error del pronóstico no se modela.

## Costo estimado de API

- **Open-Meteo (Módulo 2) y Telegram Bot API (Módulo 3):** **$0.00 USD** (gratuitos para el volumen del caso).
- **LLM (Módulo 3):** API de Anthropic. **Medido** con 4 alertas reales: ~1,000 tokens de entrada y ~120 de salida por alerta, con `effort: low`.

| Modelo | Precio (entrada / salida por 1M tokens) | Costo por alerta (medido) | Latencia mediana | Día de tormenta (42 alertas) |
|---|---|---|---|---|
| **`claude-haiku-5-5`** *(por defecto)* | $0.10 / $0.50 | ~$0.0002 USD | 1.6 s | ~$0.01 USD |
| `claude-sonnet-5-5` | $2 / $10 | ~$0.003 USD | 1.9 s | ~$0.13 USD |
| `claude-opus-5-5` | $4 / $20 | ~$0.006 USD | 2.2 s | ~$0.27 USD |
| Plantilla (`--sin-llm` o respaldo) | — | $0 | — | $0 |

Cada envío deja en `logs/agente_telegram.jsonl` los tokens, la latencia y el costo. Detalle en [modulo3_agente_telegram/README.md](modulo3_agente_telegram/README.md).

Ver arquitectura completa, principios de programación funcional y Modelo Entidad-Relación (ERD) en [docs/arquitectura_y_modelo_datos.md](docs/arquitectura_y_modelo_datos.md).
