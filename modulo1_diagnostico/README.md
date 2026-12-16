# Módulo 1: diagnóstico operacional

Responde P1–P5 con 30 días de datos horarios de 14 zonas de Monterrey (10,080 registros). Exporta las 4 tablas con las que trabaja el motor del Módulo 2.

## Hallazgos en una línea

| Pregunta | Respuesta |
|---|---|
| **P1 · Saturación** | Solo en 12–14 h y 19–21 h: 513 horas y 13,657 pedidos. El 68 % es hora pico seca pagada a tarifa base; con recargo, 0 horas saturadas. |
| **P2 · Variable externa** | La precipitación, en tijera: pedidos +13 a +27 % y repartidores −9 a −25 %. En pico, 36 % → 96 % de horas saturadas. |
| **P3 · Zonas** | Santiago (−40 % de flota) y Carretera Nacional (−30 %) son críticas. Santa Catarina y Apodaca Huinalá quedan en vigilancia. |
| **P4 · Calibración** | No está calibrado: 36,111 MXN pagados sin riesgo (3, 7, 14 y 22 de marzo) y 147 horas saturadas en tormentas sin bono (5, 8, 25 y 28 de marzo). |
| **P5 · Earnings** | No es una relación simple: cada MXN suma 2.78 % de la flota con lluvia, y solo en la misma hora. |

## Archivos

| Archivo | Qué contiene |
|---|---|
| `01_proceso_etl.ipynb`, `src/etl.py` | Limpieza, controles de calidad y reparación de polígonos (`data/raw/` → `data/processed/`). |
| `02_diagnostico_p1_p5.ipynb`, `src/metricas.py` | Análisis P1–P5, las 6 figuras de `figuras/` y las tablas de `data/insights/`. |
| `resumen_hallazgos.pdf` / `.md` | Entregable ejecutivo de 1 página. |
| `informe_hallazgos_completo.pdf` / `.md` | Informe con figuras, tablas y método. |
| `src/zonas.py` | Asigna una coordenada a su zona con los polígonos. También lo usa el Módulo 2. |
| `data/insights/` | Base operativa, efecto de la lluvia, sensibilidad por zona y respuesta al pago. |

## Rigor

**Tres confusoras controladas:**
- **Hora del día:** cada hora con lluvia se compara con la misma zona y hora en seco.
- **Bonos en tormenta:** el efecto de la lluvia se mide solo en los 8 eventos sin bono.
- **Recargo de hora pico:** la base se toma a tarifa base.

**Por qué importa el tercero:** sin ese control, la caída de flota por lluvia en pico parece de −37 %; con él es de −18 %. Las conclusiones se mantienen y la magnitud se corrige.

**Intervalos:** se calculan remuestreando eventos completos.

## Cómo reproducir (desde `repository/`)

```bash
python modulo1_diagnostico/src/etl.py
python -m pytest modulo1_diagnostico/tests -q
jupyter nbconvert --to notebook --execute --inplace modulo1_diagnostico/02_diagnostico_p1_p5.ipynb
```
