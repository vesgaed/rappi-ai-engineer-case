# Rappi · Sistema de Alertas Operacionales con AI (Monterrey)

Caso técnico AI Engineer: detectar con anticipación cuándo la lluvia va a desbalancear la operación (pedidos vs. repartidores) y enviar alertas accionables a Telegram.

| Módulo | Peso | Qué resuelve | Estado |
|---|---|---|---|
| 1. Diagnóstico operacional | 25% | P1–P5 sobre 30 días de datos horarios de 14 zonas | 🟡 ETL listo · análisis en curso |
| 2. Motor de alertas con API de clima | 35% | Forecast de lluvia → riesgo por zona → incentivo recomendado | ⚪ Pendiente |
| 3. Agente AI + Telegram | 40% | LLM redacta la alerta y la envía a Telegram | ⚪ Pendiente |

## Estructura

Sigue la estructura sugerida por el caso: un directorio por módulo y este README.

```
rappi-case/
├── modulo1_diagnostico/              # Notebook + visualizaciones
│   ├── 01_proceso_etl.ipynb          # evidencia del ETL y calidad de datos
│   ├── 02_diagnostico_p1_p5.ipynb    # análisis P1–P5
│   ├── resumen_hallazgos.md          # entregable de 1 página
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
├── modulo2_motor_alertas/            # Script del motor de decisión
├── modulo3_agente_telegram/          # Agente AI + integración Telegram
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
```

Variables de entorno (módulos 2 y 3): copiar `.env.example` a `.env` y completar.

## Datos

Fuente: `rappi_delivery_case_data.xlsx` del caso (datos sintéticos). Las 3 hojas exportadas a CSV están en `modulo1_diagnostico/data/raw/` **tal cual**; toda la limpieza la hace el ETL:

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

_Se completará con el Módulo 3._
