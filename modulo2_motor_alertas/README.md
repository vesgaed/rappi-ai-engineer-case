# Módulo 2 — Motor de alertas tempranas con API de clima (35%)

> Pendiente. Se construye sobre las tablas de `modulo1_diagnostico/data/insights/` que genera el Módulo 1.

## Qué debe hacer
1. **Clima:** forecast horario de precipitación (Open-Meteo recomendado, sin API key) en los 14 centroides de `zones_catalog_enriched.csv`, con `timezone=America/Monterrey`.
2. **Mapeo:** coordenada → zona con `asignar_zona` de `modulo1_diagnostico/src/zonas.py` (point-in-polygon + respaldo por cercanía).
3. **Decisión:** umbral de mm/h por zona, anticipación (1 h vs. 3 h), ratio proyectado, earnings "de X a Y MXN", zonas secundarias.
4. **Deduplicación:** no repetir la alerta del mismo evento y zona (ventana configurable).
5. **Salida:** el bloque de texto del enunciado (Zona / Precipitación / Riesgo / Acción / Zonas secundarias).

## Entregables
- `motor.py`: script ejecutable.
- `justificacion_umbrales.md`: 1 página con la evidencia histórica de cada regla.

## Preguntas que debe responder (del caso)
- ¿Qué umbral de mm/h dispara la alerta? ¿Es el mismo para todas las zonas?
- ¿Con cuánta anticipación actuar? ¿Forecast de 1 h o de 3 h?
- ¿Cuánto debe subir el earnings? Un número estimado desde el histórico.
- ¿Cómo se evita enviar dos veces la misma alerta?
