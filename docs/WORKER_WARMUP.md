# Worker-only initialization warmup

Gunicorn now reads `/app/backend/gunicorn_conf.py`. This path was checked against
the actual Dockerfile: `COPY backend /app/backend`, `WORKDIR /app/backend`, and
the existing shell CMD. Compose and its development override do not replace that
command; both entrypoints pass its arguments through unchanged.

Only `--config /app/backend/gunicorn_conf.py` was added. The existing model,
embedding configuration, single worker/two threads, output budget, timeouts,
retries, bind address, and logging flags are unchanged. No preload is enabled.

The config module contains only a function definition. Gunicorn calls
`post_worker_init` after worker fork/application initialization. Only then does
the hook import the backend service and call `warm_assistant()`. The service
uses the existing process-local singleton and lock. Each worker warms its own
assistant; it never obtains a live Chroma client from the master through this
hook. Do not initialize the assistant in a master hook or AppConfig.ready().
Increasing the number of workers is not part of this patch; concurrent Chroma
access by multiple processes still requires separate deployment validation.

When RAG_LIVE_ENABLED is false, warmup returns without opening the knowledge base.
When enabled, it loads settings, validates/fingerprints the existing dataset,
builds the manifest, and opens/checks the existing collection with create=False.
It does not call retrieval, embeddings, or chat completions. No ingestion,
collection creation, index rebuild, or source-data mutation is introduced.
As before, opening Chroma's persistent client can perform internal maintenance;
this is not a promise of filesystem-level read-only Chroma access.

On warmup failure the hook logs only the exception class, then lets the worker
start. The assistant is assigned only after successful construction, so a failed
attempt leaves lazy request-time initialization available under the same lock.
Warmup failure therefore does not imply the knowledge base is ready. Existing
readiness checks remain unchanged. Review failure logs after deployment.

Initialization spans, under a `worker_warmup` trace UUID, include:

- `settings_loading`
- `dataset_validation_fingerprinting`
- `manifest_construction`
- `chromadb_initialization`
- `collection_compatibility_validation` (nested inside Chroma initialization)

Do not sum parent and child inclusive durations. Initialization on subsequent
requests uses the cached assistant; lazy paths still produce the same detailed
spans after a failed warmup. No prompt or provider request parameters are changed.

Warmup moves cold initialization into worker startup; it does not eliminate its
cost or accelerate model inference. The observed 5.11-second cold cost is a
candidate first-request saving, not a measured result of this patch. Cold page
faults on the first actual vector query, exact-reference indexing, system-prompt
loading and lazy API client creation may still occur on a later request.

## Owner deployment after reviewing and publishing the change

```bash
cd /var/www/taxyar
git pull --ff-only origin main
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d --build taxyar-api
docker compose -p taxyar -f docker-compose.yml ps
curl -fsS http://127.0.0.1:3100/api/health/live/
curl -fsS http://127.0.0.1:3100/api/health/ready/
docker compose -p taxyar -f docker-compose.yml logs --since=10m taxyar-api
```

Check for worker_warmup timing summaries and any sanitized warmup failure warning.
Compare subsequent real request initialization spans. No live request, restart,
deployment, or project database opening was executed during implementation tests.
Tests use mocked warmup clients and actual temporary databases for span coverage.
The actual Linux Gunicorn/Docker startup must still be checked in the deployment
environment; Windows unit tests do not establish native fork behavior or measured
production latency savings.
