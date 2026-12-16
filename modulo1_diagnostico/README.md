# Módulo 1 — Diagnóstico Operacional (25%)

> Fundamento analítico del sistema: responde **P1–P5** sobre 30 días de datos horarios de 14 zonas de Monterrey (`10,080` registros) y exporta las 4 tablas puente que parametrizan el Módulo 2.

## Mapa de archivos (dónde está cada cosa y por qué)
- `01_proceso_etl.ipynb` y `src/etl.py`: limpieza reproducible, auditoría de calidad y reparación de polígonos sobre los 3 CSV originales (`data/raw/`), generando las tablas auditadas en `data/processed/`.
- `02_diagnostico_p1_p5.ipynb` y `src/metricas.py`: análisis completo y autocontenido de **P1–P5** (controlando hora del día, endogeneidad de incentivos y dinámica horaria sin inercia), generación de gráficos en `figuras/` y exportación de `data/insights/*.csv`.
- `resumen_hallazgos.pdf` / `resumen_hallazgos.md`: entregable ejecutivo en **1 página** con patrones encontrados e impacto cuantificado en la operación (PDF y Markdown).
- `informe_hallazgos_completo.pdf` / `informe_hallazgos_completo.md`: informe extendido ilustrado con las 6 figuras, tablas completas con ratios y metodología detallada (PDF y Markdown).
- `src/zonas.py`: asignación geográfica coordenada → zona operacional (reutilizada directamente por el Módulo 2).

## Cómo reproducir (desde `repository/`)
```bash
python modulo1_diagnostico/src/etl.py
python -m pytest modulo1_diagnostico/tests/test_datos.py -q
```
