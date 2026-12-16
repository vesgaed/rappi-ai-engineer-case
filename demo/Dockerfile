# Demo en vivo (simulador). Contexto de construcción: la carpeta repository/ (ver docker-compose.yml).
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8 \
    DEMO_HOST=0.0.0.0 DEMO_PUERTO=8080
WORKDIR /app

COPY demo/requirements-demo.txt demo/requirements-demo.txt
RUN pip install --no-cache-dir -r demo/requirements-demo.txt

# Solo el código y los datos que la demo lee. El .env NO se copia: lo inyecta docker compose.
COPY modulo1_diagnostico/src modulo1_diagnostico/src
COPY modulo1_diagnostico/data/processed modulo1_diagnostico/data/processed
COPY modulo1_diagnostico/data/insights modulo1_diagnostico/data/insights
COPY modulo2_motor_alertas modulo2_motor_alertas
COPY modulo3_agente_telegram modulo3_agente_telegram
COPY demo demo

RUN useradd --create-home demo && mkdir -p logs demo/datos_simulados modulo2_motor_alertas/data modulo3_agente_telegram/data && chown -R demo /app/logs /app/demo/datos_simulados \
    /app/modulo2_motor_alertas/data /app/modulo3_agente_telegram/data
USER demo
EXPOSE 8080
CMD ["python", "demo/servidor.py"]
