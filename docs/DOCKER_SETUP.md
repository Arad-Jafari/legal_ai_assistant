# Docker setup (TaxYar)

Isolated Compose project `taxyar`. Does not use BrandHub host port `3000` or Tivan host port `8080`.

For the full GitHub → VPS → Docker operational workflow (branches, `/var/www/taxyar`, rollback, Chroma, safety), see **[`DEPLOYMENT.md`](DEPLOYMENT.md)**.

## Services

| Service       | Container     | Role                                      |
|---------------|---------------|-------------------------------------------|
| `taxyar-db`   | `taxyar-db`   | PostgreSQL 16 (internal network only)     |
| `taxyar-api`  | `taxyar-api`  | Django / Gunicorn (`APP_PORT`, default 8000) |
| `taxyar-web`  | `taxyar-web`  | Nginx SPA + reverse proxy `/api` `/admin` |

Volumes: `taxyar_postgres_data`, `taxyar_chroma_data`  
Network: `taxyar_net`

Public URL (default): `http://SERVER_IP:3100` via `TAXYAR_HTTP_PORT` → container `:80`.

## Production (VPS)

Use the base file only so local override ports are not published:

```bash
cp .env.production.example .env
# edit secrets, DJANGO_ALLOWED_HOSTS, CSRF/CORS origins

docker compose -p taxyar -f docker-compose.yml --env-file .env up -d --build
docker compose -p taxyar -f docker-compose.yml ps
curl -fsS http://127.0.0.1:3100/api/health/live/
curl -fsS http://127.0.0.1:3100/api/health/ready/
```

Stop this stack only (never `-v` unless you intend to wipe TaxYar data):

```bash
docker compose -p taxyar -f docker-compose.yml down
```

## Local demo

`docker-compose.override.yml` is auto-merged and publishes loopback tooling ports `55432` (Postgres) and `58000` (API):

```bash
cp .env.example .env
docker compose -p taxyar up -d --build
curl -fsS http://127.0.0.1:3100/api/health/live/
```

## Chroma / RAG data

Processed corpora are not committed. Populate `taxyar_chroma_data` before claiming RAG readiness (see `scripts/init_chroma_volume.ps1` / ingest scripts). Never run `docker compose down -v` casually.

## Live inference

Set `RAG_LIVE_ENABLED=true` and provide `OPENAI_API_KEY` only when paid OpenRouter calls are intentional.
