# Rappi · Sistema de Alertas Operacionales con AI (Monterrey)

Caso técnico AI Engineer: detectar con anticipación cuándo la lluvia va a desbalancear la operación (pedidos vs. repartidores) y enviar alertas accionables a Telegram.

| Módulo | Peso | Qué resuelve | Estado |
|---|---|---|---|
| 1. Diagnóstico operacional | 25% | P1–P5 sobre 30 días de datos horarios de 14 zonas | 🟢 Completado (ETL + P1–P5 + resumen PDF + tablas puente) |
| 2. Motor de alertas con API de clima | 35% | Forecast de lluvia → riesgo por zona → incentivo recomendado | 🟢 Completado (`motor.py` + Open-Meteo + justificación) |
| 3. Agente AI + Telegram | 40% | LLM redacta la alerta y la envía a Telegram | 🟢 Completado (`agente.py` + multi-LLM + guardrail + Telegram) |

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
│   ├── justificacion_umbrales.pdf    # Entregable ejecutivo de 1 página (PDF)
│   ├── justificacion_umbrales.md     # Versión Markdown de la justificación de umbrales
│   ├── src/                          # clima.py, reglas.py, deduplicacion.py
│   └── tests/                        # tests unitarios y backtesting del motor
├── docs/
│   └── arquitectura_y_modelo_datos.md # Arquitectura funcional, ERD y Q&A
├── modulo3_agente_telegram/          # Agente AI + integración Telegram
│   ├── agente.py                     # Orquestador CLI end-to-end
│   ├── src/                          # config, modelos, prompts, llm, telegram_client, memoria_y_resumen
│   └── tests/                        # tests unitarios y flujo end-to-end offline
├── simulador_operacion.py            # Consola de gestión y simulación operacional (estado, limpiar, escenario, ciclo)
├── interfaz_web.py                   # Centro de control visual local (http.server + mapa WKT SVG)
├── web/                              # Interfaz HTML/JS autocontenida
├── README.md                         # Instrucciones de reproducción
├── requirements.txt                  # dependencias
└── .env.example                      # variables de entorno (placeholders)
```

## Cómo reproducir

Requisitos: Python 3.14 (versión con la que se probó) y git.

```bash
# 1. Entorno
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS / Linux
pip install -r requirements.txt

# 2. ETL: genera modulo1_diagnostico/data/processed/ desde data/raw/
python modulo1_diagnostico/src/etl.py

# 3. Tests
python -m pytest -q

# 4. Análisis: abrir los notebooks en orden
#    modulo1_diagnostico/01_proceso_etl.ipynb
#    modulo1_diagnostico/02_diagnostico_p1_p5.ipynb

# 5. Motor de alertas (Módulo 2)
python modulo2_motor_alertas/motor.py                 # en vivo (Open-Meteo)
python modulo2_motor_alertas/motor.py --demo          # escenario demostrativo
python modulo2_motor_alertas/motor.py --escenario tormenta_pico --sin-dedup
# 6. Agente AI + Telegram (Módulo 3)
python modulo3_agente_telegram/agente.py --verificar-telegram             # valida bot y detecta chat_id
python modulo3_agente_telegram/agente.py --demo --dry-run                 # vista previa sin enviar
python modulo3_agente_telegram/agente.py --demo                           # envío real a Telegram (requiere .env)
python modulo3_agente_telegram/agente.py --resumen-diario "2024-03-08" --dry-run

# 7. Consola de gestión y simulación operacional (M1-M3)
python simulador_operacion.py estado
python simulador_operacion.py limpiar
python simulador_operacion.py escenario --escenario tormenta_pico --dry-run
python simulador_operacion.py ciclo --dry-run --sin-llm

# 8. Interfaz visual web (Centro de Control)
python interfaz_web.py --abrir          # abre http://127.0.0.1:8050 en el navegador
```

### Ejecutar con LLM 100% Local (Ollama — $0 USD)
1. Instala Ollama en Windows (`winget install Ollama.Ollama`) y descarga un modelo ligero ideal para CPU/16 GB RAM:
   ```bash
   ollama pull qwen2.5:3b
   ```
2. En `repository/.env` (copiado desde `.env.example`):
   ```ini
   LLM_PROVIDER=ollama
   LLM_MODEL=qwen2.5:3b
   LLM_BASE_URL=http://127.0.0.1:11434/v1/chat/completions
   ```
3. Verifica la conexión local sin gastar tokens:
   ```bash
   python modulo3_agente_telegram/agente.py --verificar-llm
   ```

Variables de entorno (módulos 2 y 3): copiar `.env.example` a `.env` y completar.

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

## Costo estimado de API

- **Open-Meteo (Módulo 2) y Telegram Bot API (Módulo 3):** **$0.00 USD** (gratuitos para el volumen del caso).
- **LLM (Módulo 3):** cada alerta consume ~`420` tokens de entrada + ~`95` tokens de salida (`~515` tokens totales):

| Proveedor / Modelo | Costo por alerta | 150 alertas/mes (operación intensa) | Notas |
|---|---|---|---|
| **Google Gemini (`gemini-2.0-flash`)** *(recomendado)* | **`~$0.00008 USD`** | `~$0.012 USD/mes` | Mínimo costo y latencia |
| **OpenAI (`gpt-4o-mini`)** | **`~$0.00012 USD`** | `~$0.018 USD/mes` | Excelente relación costo/calidad |
| **Anthropic (`claude-3-5-haiku-latest`)** | **`~$0.00072 USD`** | `~$0.11 USD/mes` | Muy estable en formato |
| **OpenAI (`gpt-4o`)** | **`~$0.0020 USD`** | `~$0.30 USD/mes` | Mayor costo; innecesario para alertas cortas |
| **Plantilla determinista (`--sin-llm` / fallback)** | **`$0.00 USD`** | `$0.00 USD` | Respaldo automático ante fallos o sin API key |

Ver arquitectura completa, principios de programación funcional y Modelo Entidad-Relación (ERD) en [docs/arquitectura_y_modelo_datos.md](docs/arquitectura_y_modelo_datos.md).
