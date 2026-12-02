# تکس یار (TaxYar)

دستیار هوشمند حقوقی، مالی و مالیاتی — experimental Persian RAG assistant.

**Not** verified professional legal advice. **Not** production-ready for commercial payments.

## Current status

Phases **1–10** implemented for PoC scope:

- Phases 1–7: native RAG + evaluation (preserved)
- Phase 8: Django REST backend + Tax Coin wallet
- Phase 9: Persian RTL React frontend
- Phase 10: MVP reliability / security / demo readiness

Phase 10 readiness: see `docs/PHASE_10_MVP_COMPLETION_REPORT.md` and `docs/MVP_DEMO_RUNBOOK.md`.

Paid OpenRouter evaluation still requires explicit owner authorization (`--live` CLIs). Runtime `RAG_LIVE_ENABLED` may be true for the demo stack — do not treat that as authorization to run evaluation pilots.

## Local development

```bash
# Backend
cd backend
python -m venv ../.venv
source ../.venv/bin/activate   # Windows: ..\.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_batax --development
python manage.py runserver 8000

# Frontend (other terminal)
cd frontend
npm install
npm run dev
```

App (Vite): `http://localhost:5173` · API proxy to `:8000`

## Docker development

Isolated Compose project **`taxyar`**. Local override publishes loopback tooling ports only (`55432` DB, `58000` API). Public app still uses host **3100**.

```bash
cp .env.example .env
# set DATABASE_PASSWORD and DJANGO_SECRET_KEY

docker compose -p taxyar up -d --build
curl -fsS http://127.0.0.1:3100/api/health/live/
```

See `docs/DOCKER_SETUP.md`.

## Production VPS

Full guide: **[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md)**.

Intended path: `/var/www/taxyar` · branch: **`main`** · host port: **3100**.

```bash
cd /var/www/taxyar
git pull origin main

docker compose -p taxyar -f docker-compose.yml --env-file .env build
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d

docker compose -p taxyar -f docker-compose.yml ps
curl -fsS http://127.0.0.1:3100/api/health/live/
curl -fsS http://127.0.0.1:3100/api/health/ready/
```

Always use `-f docker-compose.yml` on the VPS so `docker-compose.override.yml` is not merged. Never run `docker compose down -v` during normal deploys.

## Environment

| In Git | On VPS only |
|--------|-------------|
| `.env.example` | `.env` (real secrets) |
| `.env.production.example` | |

Required for Docker/production (no secrets in Git): `DJANGO_SECRET_KEY`, `DATABASE_PASSWORD`, `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS`, `TAXYAR_HTTP_PORT`, `APP_PORT`, database name/user, `APP_ENV`. Optional: `OPENAI_API_KEY`, `RAG_LIVE_ENABLED`.

## Ports

| Layer | Port |
|-------|------|
| Host (public) | **3100** → `taxyar-web` |
| Web container (Nginx) | **80** |
| API container (Gunicorn) | **8000** (internal) |
| Database | **5432** (internal only) |

Do not use host `3000` (BrandHub) or `8080` (Tivan).

## Data

Named Docker volumes (survive `down`, destroyed by `down -v`):

- `taxyar_postgres_data` — PostgreSQL
- `taxyar_chroma_data` — Chroma / RAG embeddings

RAG corpora are not in Git. Restore or ingest Chroma on a fresh VPS before expecting production RAG.

## Deployment

```text
git pull origin main
docker compose -p taxyar -f docker-compose.yml --env-file .env build
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d
```

Migrations/collectstatic run via `taxyar-api` entrypoint on start. Details: `docs/DEPLOYMENT.md`.

## Rollback

On the VPS clone, check out a known-good commit on `main`, rebuild, and `up -d` **without** removing volumes:

```bash
cd /var/www/taxyar
git log --oneline -10
git checkout <good-commit-sha>
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d --build
curl -fsS http://127.0.0.1:3100/api/health/live/
```

Then return to latest with `git checkout main && git pull origin main` and redeploy the same way.

## Brand

- Persian: **تکس یار**
- English: **TaxYar**
- Product: دستیار هوشمند حقوقی، مالی و مالیاتی

Internal Docker/Django package names (e.g. `batax_site`, `seed_batax`, coupon `BATAX100`) are preserved intentionally.
