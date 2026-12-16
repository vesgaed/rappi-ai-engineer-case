# Arquitectura del Sistema, Programación Funcional y Modelo Entidad-Relación

> Documento técnico transversal de los 3 módulos de **Sistema de Alertas Operacionales con AI (Rappi Monterrey)**.

---

## 1. Arquitectura End-to-End ("Functional Core, Imperative Shell")

Todo el sistema sigue el patrón **Núcleo Funcional, Borde Imperativo** (*Functional Core, Imperative Shell*):
- **Núcleo Funcional (puro, sin efectos secundarios):** transformaciones de DataFrames en el ETL, cálculo de métricas y proyecciones operacionales, reglas de umbral/riesgo, evaluación de deduplicación/memoria, construcción de *prompts*, *guardrails* de validación numérica y renderizado determinista. Todas las entidades de dominio usan `@dataclass(frozen=True)` (inmutabilidad).
- **Borde Imperativo (I/O explícito e inyectable):** lectura/escritura de CSV y estado JSON, peticiones HTTP a Open-Meteo, llamadas HTTP a proveedores LLM, envío a Telegram Bot API y bitácoras `logs/*.jsonl`. Los adaptadores HTTP aceptan funciones `http_get` / `http_post` inyectables para pruebas deterministas sin red.

```mermaid
flowchart LR
    subgraph M1["Módulo 1 · Diagnóstico (25%)"]
        RAW["data/raw/*.csv\n(Fuente inmutable)"] --> ETL["etl.py\n(extraer → normalizar → auditar → transformar)"]
        ETL --> PROC["data/processed/*.csv"]
        PROC --> NB["02_diagnostico_p1_p5.ipynb"]
        NB --> INS["data/insights/*.csv\n(4 tablas puente)"]
    end
    subgraph M2["Módulo 2 · Motor de Alertas (35%)"]
        API["Open-Meteo API\n(14 centroides · America/Monterrey)"] --> CLIMA["clima.py\n(zonas.asignar_zona WKT)"]
        INS --> REGLAS["reglas.py\n(Núcleo puro de proyección y earnings)"]
        CLIMA --> REGLAS
        REGLAS --> DEDUP["deduplicacion.py\n(evaluar_deduplicacion pura + estado)"]
    end
    subgraph M3["Módulo 3 · Agente AI + Telegram (40%)"]
        DEDUP --> MEM["memoria_y_resumen.py\n(Anti-fatiga + memoria)"]
        MEM --> PROMPT["prompts.py\n(Prompt + Guardrail numérico)"]
        PROMPT --> LLM["llm.py\n(Multi-LLM + Fallback determinista)"]
        LLM --> TG["telegram_client.py\n(Telegram Bot API)"]
    end
```

### Flujo de Ejecución y Degradación Elegante

```mermaid
sequenceDiagram
    participant API as Open-Meteo API
    participant M2 as Motor (Módulo 2)
    participant MEM as Memoria & Anti-Fatiga
    participant LLM as LLM + Guardrail
    participant TG as Telegram Bot API

    M2->>API: GET batch 14 centroides (reintentos x3)
    API-->>M2: Series horarias precipitation (mm/hr)
    M2->>M2: Mapeo WKT + Proyección ratio + Earnings X→Y
    M2->>MEM: Alertas candidatas (inmutables)
    MEM->>MEM: Filtro memoria 3h + Top-3 + Consolidado
    loop Por cada notificación a enviar
        MEM->>LLM: Alerta estructurada
        alt LLM disponible y pasa guardrail numérico
            LLM-->>MEM: Mensaje 10s validado + costo USD
        else Sin API key, fallo HTTP o alucinación numérica
            LLM-->>MEM: Fallback determinista validado ($0 USD)
        end
        MEM->>TG: POST sendMessage (reintentos + fallback texto plano)
        TG-->>MEM: ok / message_id (solo si ok=True se guarda en memoria)
    end
```

---

## 2. Modelo Entidad-Relación (ERD)

```mermaid
erDiagram
    ZONA_CATALOGO ||--|| ZONA_POLIGONO : "tiene geometría 1:1"
    ZONA_CATALOGO ||--o{ OPERACION_HORARIA : "registra 1:N"
    EVENTO_LLUVIA ||--o{ OPERACION_HORARIA : "agrupa 1:N"
    ZONA_CATALOGO ||--o{ BASE_OPERATIVA_ZONA_HORA : "define base 1:N"
    ZONA_CATALOGO ||--o{ EFECTO_LLUVIA_ZONA_BIN : "mide elasticidad lluvia 1:N"
    ZONA_CATALOGO ||--|| SENSIBILIDAD_ZONA : "clasifica 1:1"
    ZONA_CATALOGO ||--|| RESPUESTA_EARNINGS_ZONA : "calibra incentivo 1:1"
    ZONA_CATALOGO ||--o{ PRONOSTICO_HORARIO : "recibe forecast 1:N"
    ZONA_CATALOGO ||--o{ ALERTA_OPERACIONAL : "dispara 1:N"
    ZONA_CATALOGO ||--o| ESTADO_MEMORIA_ZONA : "mantiene cooldown 1:0..1"
    ALERTA_OPERACIONAL ||--o{ NOTIFICACION_TELEGRAM : "genera 1:N"

    ZONA_CATALOGO {
        int zone_id PK
        string zone UK
        float latitude_center
        float longitude_center
        float area_km2
        string size_bucket
        string urban_profile
        string terrain_profile
        int elevation_rel_m
        string road_access_type
        string neighbor_zones
        string description
    }
    ZONA_POLIGONO {
        int zone_id PK,FK
        string zone
        text geometry_wkt
    }
    EVENTO_LLUVIA {
        int evento_id PK
        date fecha
        int hora_inicio
        int horas
        float lluvia_max_mm
        bool incentivado
    }
    OPERACION_HORARIA {
        date date PK
        int hour PK
        int zone_id PK,FK
        int evento_id FK
        int connected_rt
        int orders
        float earnings
        float precipitation_mm
        float ratio
        string operational_regime
    }
    BASE_OPERATIVA_ZONA_HORA {
        string zone PK,FK
        int hour PK
        string day_type PK
        float pedidos_base
        float repartidores_base
        float earnings_ref
        float ratio_base
    }
    EFECTO_LLUVIA_ZONA_BIN {
        string zone PK,FK
        string rain_bin PK
        float d_pedidos
        float d_repartidores
        float ratio_lluvia
        float pct_saturadas
    }
    SENSIBILIDAD_ZONA {
        string zone PK,FK
        float d_ratio
        float ic90_bajo
        float ic90_alto
        string nivel_sensibilidad
    }
    RESPUESTA_EARNINGS_ZONA {
        string zone PK,FK
        float pendiente_rt_por_mxn
        float intercepto_rt
        float earnings_ref_pico
        float prima_necesaria
        float earnings_recomendado
    }
    PRONOSTICO_HORARIO {
        string fuente PK
        datetime timestamp PK
        string zone PK,FK
        float precipitation_mm
        float lat_api
        float lon_api
        string metodo_mapeo
        float distancia_grilla_km
    }
    ALERTA_OPERACIONAL {
        string alerta_id PK
        string zone FK
        datetime timestamp_referencia
        datetime hora_objetivo
        string tipo_alerta
        string riesgo
        float ratio_proyectado
        int earnings_actual_mxn
        int earnings_recomendado_mxn
        bool es_escalamiento
    }
    ESTADO_MEMORIA_ZONA {
        string zone PK,FK
        datetime emitida_en
        string riesgo
        string tipo_alerta
        int earnings_recomendado_mxn
        bool notificada_telegram
    }
    NOTIFICACION_TELEGRAM {
        string notificacion_id PK
        string alerta_id FK
        string proveedor_llm
        string modelo_llm
        string modo_redaccion
        float costo_usd
        int latencia_ms
        bool telegram_ok
        text mensaje_texto
    }
```

---

## 3. Manejo de Errores y Degradación Elegante

| Módulo | Excepción | Causa | Comportamiento / Recuperación |
|---|---|---|---|
| **Módulo 1** | `ErrorDatosETL` (`ValueError`) | CSV faltante, columnas inválidas, duplicados, nulos, `connected_rt == 0` o centroide mal asignado | Aborta el pipeline antes de escribir salidas corruptas y registra evento en `logs/etl_auditoria.jsonl`. |
| **Módulo 2** | `ErrorConfiguracionMotor` | Falta alguna tabla puente en `data/insights/` o catálogo | Detiene el arranque con instrucción exacta para correr `python modulo1_diagnostico/src/etl.py`. |
| **Módulo 2** | `ErrorClimaAPI` | Timeout, HTTP 5xx/429 o error de red en Open-Meteo | Reintenta 3 veces con backoff (`0.5s, 1.0s`); si persiste, falla limpiamente sugiriendo `--demo` o `--fecha-historica`. |
| **Módulo 3** | `ErrorProveedorLLM` | Cuota agotada, timeout o respuesta que viola el guardrail numérico | Registra warning y **degrada automáticamente** a `renderizar_mensaje_determinista` (garantiza continuidad operativa). |
| **Módulo 3** | `ErrorTelegramAPI` | Error de red, HTTP 429/5xx o error de formato `parse_mode` | Reintenta; si falla formato Markdown/HTML reintenta en texto plano; si falla el envío **no marca la alerta como enviada en memoria**. |

---

## 4. Estándar de Logging y Auditoría (`repository/logs/`)

Cada módulo emite logs estructurados mediante `logging` (`rappi.modulo1.*`, `rappi.modulo2.*`, `rappi.modulo3.*`) y escribe trazas JSONL auditables:
- `logs/etl_auditoria.jsonl`: fecha de corrida, filas procesadas, resultados de auditoría crítica y archivos generados.
- `logs/motor_alertas.jsonl`: timestamp de ejecución, fuente climática, alertas emitidas y alertas suprimidas por deduplicación.
- `logs/agente_telegram.jsonl`: proveedor/modelo LLM, costo estimado en USD, resultado de validación del guardrail, latencia y `message_id` de Telegram.

---

## 5. Respuestas de Arquitectura para Q&A (Módulo 3)

1. **¿Cómo maneja el sistema los falsos positivos (lluvia pronosticada que no llega)?**
   - Gracias al hallazgo de P5 en `modulo1_diagnostico/02_diagnostico_p1_p5.ipynb` (**respuesta instantánea sin inercia hora a hora**), el motor **no activa incentivos a 3 horas**: un pronóstico en `t+3 h` emite únicamente `PRE_ALERTA_MONITOREO` sin gasto. Solo si la lluvia se confirma dentro de la ventana `1–2 h` (`ACCION_INMEDIATA`) se recomienda subir `earnings` en los próximos 30 min, y como la evaluación corre cada hora, si el pronóstico desaparece se apaga de inmediato.
2. **¿Cómo evitamos *alert fatigue*?**
   - Tres capas combinadas: (i) **compuerta de relevancia** (umbral de lluvia diferenciado por sensibilidad/franja + filtro `pedidos_proy >= 3.0` + `ratio_proy >= 1.35`), (ii) **memoria con cooldown de 3 horas** que solo re-emite si hay escalamiento material, y (iii) **consolidación anti-fatiga** en el Módulo 3 (cuando `> 3` zonas disparan simultáneamente, envía las Top 3 críticas como alertas individuales y agrupa las restantes en 1 único resumen consolidado).
3. **¿Cómo escalaría este sistema a otras ciudades y 9 países de Rappi?**
   - Arquitectura desacoplada por `city_id` / `country`: (a) recalibración semanal automatizada del Módulo 1 generando las 4 tablas `insights` particionadas por ciudad, (b) ingesta climática asíncrona en *batch* por grilla geográfica en lugar de llamadas secuenciales, (c) cola de eventos (`Kafka` / `PubSub` / `SQS`) entre el Motor de Decisión y el Agente Notificador, y (d) memoria distribuida en Redis (`TTL = 3h` por `city:zone`) con canales de Telegram/Slack enrutados por `city_ops_channel`.
