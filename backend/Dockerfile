# TaxYar Django/Gunicorn API image (multi-stage).
# Context must be the repository root.
#
# Production ArvanCloud mirror: keep V3 knowledge-seed COPY and override only the base image, e.g.
#   docker compose build --build-arg BASE_IMAGE=docker.arvancloud.ir/library/python:3.12-slim
# Do not replace this file with an old backup that lacks knowledge_seed/v2+v3 or kb-entrypoint.

ARG BASE_IMAGE=python:3.12-slim
FROM ${BASE_IMAGE} AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /build/requirements.txt
RUN pip install --prefix=/install -r /build/requirements.txt


ARG BASE_IMAGE=python:3.12-slim
FROM ${BASE_IMAGE} AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/backend \
    APP_PORT=8000 \
    DJANGO_SETTINGS_MODULE=batax_site.settings

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    util-linux \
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
COPY deployment/knowledge/v2 /app/knowledge_seed/v2
COPY deployment/knowledge/v3 /app/knowledge_seed/v3
COPY docker/kb-entrypoint.sh /app/docker/kb-entrypoint.sh
COPY backend /app/backend

RUN useradd --create-home --uid 10001 taxyar \
    && mkdir -p /app/storage/chroma /app/backend/staticfiles \
    && chmod 0755 /app/docker/kb-entrypoint.sh \
    && chown -R taxyar:taxyar /app

WORKDIR /app/backend

EXPOSE 8000

# Restore the bundled knowledge base as root, then run migrations and Gunicorn as uid 10001.
ENTRYPOINT ["/app/docker/kb-entrypoint.sh"]
CMD ["sh", "-c", "exec gunicorn batax_site.wsgi:application --config /app/backend/gunicorn_conf.py --bind 0.0.0.0:${APP_PORT:-8000} --workers 1 --threads 2 --timeout 180 --graceful-timeout 30 --access-logfile - --error-logfile -"]
