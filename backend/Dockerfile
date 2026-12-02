# TaxYar Django/Gunicorn API image (multi-stage).
# Context must be the repository root.

FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /build/requirements.txt
RUN pip install --prefix=/install -r /build/requirements.txt


FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/backend \
    APP_PORT=8000 \
    DJANGO_SETTINGS_MODULE=batax_site.settings

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /install /usr/local

COPY ai /app/ai
COPY rag /app/rag
COPY prompts /app/prompts
COPY evaluation /app/evaluation
COPY config.py /app/config.py
COPY scripts /app/scripts
COPY data/processed /app/data/processed
COPY data/evaluation /app/data/evaluation
COPY backend /app/backend

RUN useradd --create-home --uid 10001 taxyar \
    && mkdir -p /app/storage/chroma /app/backend/staticfiles \
    && chown -R taxyar:taxyar /app

USER taxyar
WORKDIR /app/backend

EXPOSE 8000

# entrypoint migrates/seeds/collectstatic then exec's the CMD (signal-safe).
ENTRYPOINT ["python", "entrypoint.py"]
CMD ["sh", "-c", "exec gunicorn batax_site.wsgi:application --bind 0.0.0.0:${APP_PORT:-8000} --workers 1 --threads 2 --timeout 180 --graceful-timeout 30 --access-logfile - --error-logfile -"]
