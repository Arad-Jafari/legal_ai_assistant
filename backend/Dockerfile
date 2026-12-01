FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/backend

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install -r /app/backend/requirements.txt

COPY ai /app/ai
COPY rag /app/rag
COPY prompts /app/prompts
COPY evaluation /app/evaluation
COPY config.py /app/config.py
COPY scripts /app/scripts
COPY data/processed /app/data/processed
COPY data/evaluation /app/data/evaluation
COPY backend /app/backend

RUN useradd --create-home --uid 10001 batax \
    && mkdir -p /app/storage/chroma /app/backend/staticfiles \
    && chown -R batax:batax /app

USER batax
WORKDIR /app/backend

EXPOSE 8000

ENTRYPOINT ["python", "entrypoint.py"]
CMD ["gunicorn", "batax_site.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "2", "--timeout", "180", "--access-logfile", "-", "--error-logfile", "-"]
