# Arquitectura y modelo de datos

Documento transversal de los tres módulos del sistema de alertas de Monterrey.

## 1. Principio: núcleo puro, bordes con I/O

**Núcleo (funciones puras, sin efectos).** Comprende:
- las transformaciones del ETL;
- las métricas;
- la proyección del ratio y el cálculo de X a Y;
- la clasificación de riesgo;
- la deduplicación (`evaluar_deduplicacion` recibe un estado y devuelve otro);
- el prompt, el guardrail y el armado del mensaje.

Las entidades son `@dataclass(frozen=True)`.

**Bordes (I/O explícito).** Comprenden:
- la lectura y escritura de CSV y JSON;
- Open-Meteo, el LLM y Telegram;
- los logs JSONL.

Cada cliente HTTP acepta una función `http_get` o `http_post` inyectable. Así las 52 pruebas corren sin red ni credenciales.

```mermaid
flowchart LR
    subgraph M1["Módulo 1 · Diagnóstico"]
        RAW["data/raw/*.csv"] --> ETL["etl.py"] --> PROC["data/processed/"] --> NB["02_diagnostico_p1_p5.ipynb"] --> INS["data/insights/ (4 tablas)"]
    end
    subgraph M2["Módulo 2 · Motor"]
        API["Open-Meteo: 14 centroides + malla 0.04°"] --> CLIMA["clima.py: coordenada devuelta → zona (polígonos)"]
        INS --> REGLAS["reglas.py: ratio proyectado, riesgo, X→Y"]
        CLIMA --> REGLAS --> DEDUP["deduplicacion.py: memoria por zona"]
    end
    subgraph M3["Módulo 3 · Agente"]
        DEDUP --> AG["agente.py"]
        AG --> LLM["llm.py: dos frases en JSON + guardrail"]
        LLM --> MSG["prompts.py: el código arma el mensaje"]
        MSG --> TG["telegram_client.py"]
    end
```

## 2. Flujo de una corrida del agente

```mermaid
sequenceDiagram
    participant API as Open-Meteo
    participant M2 as Motor (Módulo 2)
    participant MEM as Memoria
    participant LLM as LLM + guardrail
    participant TG as Telegram
    M2->>API: una petición, 52 puntos (3 reintentos)
    API-->>M2: lluvia horaria por celda
    M2->>M2: celda → zona, −1 h, proyección, riesgo, X→Y
    M2->>MEM: alertas candidatas
    MEM->>MEM: suprime el mismo evento; deja pasar escalamientos
    loop 3 individuales (el resto va al consolidado)
        MEM->>LLM: datos de la alerta
        alt frases válidas (con un reintento)
            LLM-->>MEM: que_esperar + por_que_actuar
        else número inventado, vaga, LLM caído
            LLM-->>MEM: frases de plantilla
        end
        MEM->>TG: sendMessage (texto plano, 2 intentos)
    end
    TG-->>MEM: solo lo confirmado entra a la memoria
```

## 3. Decisiones de diseño y por qué

| Decisión | Alternativa descartada | Por qué |
|---|---|---|
| Reglas calibradas con el Módulo 1 + backtest | Modelo de ML (por ejemplo, gradient boosting) | Hay 8 eventos sin bono: un modelo complejo sobreajusta. Las reglas se explican en una línea, y el backtest muestra error 0.39 y detección 99 %. |
| El LLM redacta solo dos frases; el código escribe cifras, zona y horas | El LLM escribe el mensaje completo | Un número inventado en una alerta operativa cuesta dinero. Con este diseño la acción no depende del LLM. |
| Salida JSON con esquema (`output_config.format`) | Texto libre y parseo | Evita errores de formato y permite validar cada frase. |
| Plantilla como respaldo | Fallar si el LLM falla | El mensaje siempre sale. El LLM agrega contexto, pero no es un punto único de falla. |
| `urllib` de la biblioteca estándar | SDK y orquestadores (LangChain) | Son una sola llamada por alerta: sin dependencias, cada línea se puede explicar. |
| Memoria con ventana deslizante | Ventana fija de 3 h | Una tormenta de 5 h no reenvía la misma alerta a las 3 h. |
| Pago desde la hora de la lluvia | Subir el pago apenas llega el pronóstico | P5: el pago actúa solo en la misma hora, así que pagar antes no sirve. |
| Memoria de simulación separada | Una sola memoria | La demo no debe contaminar la operación real. |

## 4. Modelo de datos

```mermaid
erDiagram
    ZONA ||--|| POLIGONO : "geometría"
    ZONA ||--o{ OPERACION_HORARIA : "registra"
    EVENTO_LLUVIA ||--o{ OPERACION_HORARIA : "agrupa"
    ZONA ||--o{ BASE_OPERATIVA : "base por hora y tipo de día"
    ZONA ||--|| SENSIBILIDAD : "nivel"
    ZONA ||--|| RESPUESTA_EARNINGS : "k y pago necesario"
    EFECTO_LLUVIA_BIN ||--o{ ALERTA : "intensidad"
    ZONA ||--o{ PRONOSTICO : "celdas mapeadas"
    ZONA ||--o{ ALERTA : "dispara"
    ZONA ||--o| MEMORIA_ZONA : "último evento"
    ALERTA ||--o{ NOTIFICACION : "genera"

    ZONA {
        int zone_id PK
        string zone UK
        float lat_centro
        float lon_centro
        float area_km2
        string description
        string neighbor_zones
    }
    POLIGONO {
        int zone_id PK
        text geometry_wkt
    }
    OPERACION_HORARIA {
        date date PK
        int hour PK
        int zone_id PK
        int orders
        int connected_rt
        float earnings
        float precipitation_mm
        float ratio
    }
    EVENTO_LLUVIA {
        int evento_id PK
        date fecha
        int hora_inicio
        int horas
        bool incentivado
    }
    BASE_OPERATIVA {
        string zone PK
        int hour PK
        string day_type PK
        float pedidos_base
        float repartidores_base
        float tarifa_base
        float ratio_base
    }
    EFECTO_LLUVIA_BIN {
        string rain_bin PK
        float d_pedidos
        float d_repartidores
        int horas_zona
    }
    SENSIBILIDAD {
        string zone PK
        float d_repartidores
        float d_ratio
        float ic90_bajo
        float ic90_alto
        string nivel_sensibilidad
    }
    RESPUESTA_EARNINGS {
        string zone PK
        float pendiente_rt_por_mxn
        float pendiente_ic90_bajo
        float pendiente_ic90_alto
        float earnings_recomendado
    }
    PRONOSTICO {
        datetime timestamp PK
        string zone PK
        float precipitation_mm
        int puntos_api
        string metodo_mapeo
    }
    ALERTA {
        string zona
        string riesgo
        string tipo_alerta
        float ratio_proyectado
        float ratio_con_accion
        int earnings_actual_mxn
        int earnings_recomendado_mxn
        string aplicar_desde
        bool es_escalamiento
    }
    MEMORIA_ZONA {
        string zona PK
        datetime emitida_en
        datetime ultima_deteccion
        string riesgo
        string tipo_alerta
        int earnings_recomendado_mxn
    }
    NOTIFICACION {
        string tipo
        string proveedor
        string modelo
        string modo_redaccion
        float costo_usd
        int latencia_ms
        bool telegram_ok
        text mensaje
    }
```

## 5. Errores y degradación

| Módulo | Error | Causa | Qué pasa |
|---|---|---|---|
| 1 | `ErrorDatosETL` | Faltan columnas, hay duplicados, nulos o `connected_rt = 0`, o un centroide cae fuera de su zona | El ETL se detiene antes de escribir salidas y lo registra en `logs/etl_auditoria.jsonl`. |
| 2 | `ErrorConfiguracionMotor` | Falta una tabla de `data/insights/` | El motor no arranca y pide correr el Módulo 1. |
| 2 | `ErrorClimaAPI` | Timeout, 429 o 5xx de Open-Meteo | 3 reintentos con espera creciente; luego un error claro (se puede usar `--demo` o `--fecha-historica`). |
| 3 | `ErrorProveedorLLM` | Sin key, timeout, rechazo del modelo o frase que no pasa el guardrail | Un reintento con los motivos; si falla, plantilla. El mensaje sale igual. |
| 3 | `ErrorTelegramAPI` | Red, 429 o 5xx | 2 intentos. Si falla, la alerta **no** entra a la memoria y la próxima corrida la reintenta. |

## 6. Logs (`repository/logs/`, fuera de Git)

| Archivo | Qué registra |
|---|---|
| `etl_auditoria.jsonl` | Filas procesadas, controles de calidad y archivos generados. |
| `motor_alertas.jsonl` | Fuente del clima, alertas emitidas y suprimidas, y motivo de cada supresión. |
| `agente_telegram.jsonl` | Proveedor, modelo, tokens, latencia, costo, motivos del guardrail y resultado de Telegram. |

## 7. Preguntas de arquitectura del caso

**¿Cómo maneja los falsos positivos (lluvia pronosticada que no llega)?**
- A 3 h se emite solo una pre-alerta: "NO subir aún". No gasta nada.
- La acción llega a 1–2 h, cuando el pronóstico es más confiable.
- Aun así, el pago rige solo desde la hora de la lluvia: si la lluvia no llega en la corrida siguiente, se cancela antes de gastar.
- Ejemplo real de falsa alarma: el 7 de marzo se pagaron 85 MXN entre las 15 y las 17 h y llegó una llovizna de 0.7 mm/h.

**¿Cómo evita la alert fatigue?**
1. **Solo alerta con riesgo real.** El umbral de lluvia depende de la zona y la franja, se exigen al menos 3 pedidos y un ratio proyectado ≥ 1.5. En el backtest, el 100 % de las alertas tuvo un ratio real > 1.2.
2. **Una alerta por evento.** La memoria suprime el mismo evento mientras dure y solo deja pasar escalamientos.
3. **Pocos mensajes.** Como máximo 3 mensajes individuales y 1 consolidado por ciclo.

El 8 de marzo, con 14 zonas en tormenta, esto dejó 3 alertas por zona: pre-alerta, acción y ajuste del monto.

**¿Cómo escalaría a otras ciudades?**
- El motor ya es una función de tablas por zona: base, sensibilidad, k y polígonos. Agregar una ciudad es generar sus tablas con el mismo notebook.
- **Ciudad nueva sin historia:** arranca con los parámetros de una ciudad parecida y se recalibra con sus propios eventos. Es una actualización bayesiana: el peso de los datos propios crece con cada tormenta. La herramienta de demostración lo muestra con datos simulados de una "Ciudad B".
- **En producción:** una corrida por ciudad cada 15–30 min. Open-Meteo acepta cientos de puntos por petición. La memoria pasa a una base clave-valor por `ciudad:zona` y cada ciudad tiene su canal de Telegram.
- **Costo:** con ~$0.0002 por alerta (Haiku, medido), 100 ciudades con 40 alertas diarias costarían ~$0.80 USD al día (~$12 con Sonnet).
