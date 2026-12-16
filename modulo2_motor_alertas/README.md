# Módulo 2 — Motor de alertas tempranas con API de clima (35%)

> Implementado sobre las tablas puente de `modulo1_diagnostico/data/insights/` y los polígonos WKT de `modulo1_diagnostico/src/zonas.py`.

## Componentes
- `src/clima.py`: consulta *batch* a **Open-Meteo** (`hourly=precipitation`, `timezone=America/Monterrey`, sin API key), corrida 1 h para alinear la lluvia con `HOUR` del dataset, mapeo con los polígonos de zona y modos de simulación e histórico.
- `src/reglas.py`: proyecta el ratio con lluvia contra la **base comparable** (hora seca a tarifa base), umbrales por sensibilidad (`Crítica / Alta / Normal`) y franja (`pico / valle`), filtro de madrugada, acción inmediata (hora en curso a t+2) vs pre-alerta (t+3) y pago `"de X a Y MXN"` para llevar el ratio a `1.2`, con tope en 97 MXN (máximo histórico).
- `backtest.py`: deja un evento de lluvia fuera, ajusta con el resto y mide error y detección (error medio 0.39; detecta el 97 % de las saturaciones con el umbral 1.5; en hora pico iguala a la regla trivial "llueve en pico", su aporte está fuera de pico y en el monto).
- `src/deduplicacion.py`: deduplicación por ventana configurable (`3 h`) con re-emisión por escalamiento y auditoría en `logs/motor_alertas.jsonl`.
- `motor.py`: script ejecutable CLI y función `ejecutar_motor()` lista para el Módulo 3.
- `justificacion_umbrales.pdf` / `justificacion_umbrales.md`: documento ejecutivo de 1 página con la evidencia histórica de cada regla (PDF y Markdown).

## Cómo ejecutar (desde `repository/`)
```bash
# Consulta en vivo a Open-Meteo para las 14 zonas de Monterrey
python modulo2_motor_alertas/motor.py

# Escenario demostrativo (tormenta entrando al pico de almuerzo en 8 zonas)
python modulo2_motor_alertas/motor.py --demo --limpiar-estado

# Backtest del modelo (deja un evento fuera)
python modulo2_motor_alertas/backtest.py

# Escenarios de simulación (--escenario: frente_sur | tormenta_pico | pre_alerta_3h | llovizna_falsa_alarma | madrugada_3am)
python modulo2_motor_alertas/motor.py --escenario tormenta_pico --sin-dedup

# Inyección personalizada de lluvia (t+1, t+2, t+3)
python modulo2_motor_alertas/motor.py --hora-ref "2026-12-15 11:00" --lluvia "Santiago=5.4,7.2,6.1;Centro=0,2.5,0" --sin-dedup

# Backtesting sobre tormenta histórica real del dataset (ej. 8 de marzo, 11:00)
python modulo2_motor_alertas/motor.py --fecha-historica "2024-03-08 11:00" --sin-dedup

# Salida JSON estructurada (interfaz hacia Módulo 3)
python modulo2_motor_alertas/motor.py --demo --sin-dedup --json
```
