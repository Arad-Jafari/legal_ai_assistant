# TaxYar — GitHub → VPS → Docker deployment

Operational guide for deploying TaxYar on a shared Linux VPS alongside other projects (e.g. BrandHub on host `:3000`, Tivan on host `:8080`). TaxYar is fully isolated: its own Compose project, containers, network, volumes, and host port **3100**.

This document matches the repository as it exists today. It does not assume BrandHub/Tivan internals beyond port isolation.

## 1. GitHub repository

| Item | Value (inspected) |
|------|-------------------|
| Remote | `origin` → `git@github.com:Arad-Jafari/legal_ai_assistant.git` |
| Default / production branch | `main` (only local branch; `origin/main` exists) |
| CI | None — no `.github/workflows` in this repository |

### What lives in Git

- Application source (`backend/`, `frontend/`, `ai/`, `rag/`, …)
- `Dockerfile`s, `docker-compose.yml`, `docker-compose.override.yml`
- `docker/nginx/default.conf`
- `.env.example`, `.env.production.example`
- Docs (`docs/DEPLOYMENT.md`, `docs/DOCKER_SETUP.md`, …)

### What must never be in Git

- Real `.env` / `.env.production` / `.env.local`
- `DJANGO_SECRET_KEY`, `DATABASE_PASSWORD`, `OPENAI_API_KEY`, or other secrets
- Docker volumes / Chroma corpus / Postgres data
- `frontend/node_modules/`, `frontend/dist/`, `backend/staticfiles/`, `storage/`, `__pycache__/`

## 2. Branch workflow (recommended)

**What exists today:** only `main`.

Recommended simple flow (aligned with a shared-server GitHub → VPS model):

```text
development  →  main  →  production VPS (/var/www/taxyar)
```

- Day-to-day work: `development` (create when you need it; not present yet).
- Production deploy: always from **`main`**.
- Optional `testing` branch: only if you adopt a three-stage process later.

Do not deploy unmerged feature branches to the VPS.

## 3. VPS directory layout

Intended production path:

```text
/var/www/taxyar          # git clone of this repository
├── .env                 # real secrets — VPS only, never commit
├── docker-compose.yml
├── docker-compose.override.yml   # present in repo; do NOT merge on VPS
├── backend/
├── frontend/
├── docker/
└── …
```

Persistent data stays in **Docker named volumes** (not under the git tree):

- `taxyar_postgres_data`
- `taxyar_chroma_data`

### First-time clone (on the VPS)

```bash
sudo mkdir -p /var/www/taxyar
sudo chown "$USER":"$USER" /var/www/taxyar
git clone git@github.com:Arad-Jafari/legal_ai_assistant.git /var/www/taxyar
cd /var/www/taxyar
git checkout main
cp .env.production.example .env
# Edit .env: secrets, SERVER_IP in DJANGO_ALLOWED_HOSTS / CSRF / CORS
```

## 4. Environment strategy

| Location | Files |
|----------|--------|
| Repository | `.env.example`, `.env.production.example` |
| VPS | `.env` (copy of production example, filled with real values) |

Compose requires `.env` next to `docker-compose.yml` (`env_file` on `taxyar-api`).

Minimum production variables:

- `DJANGO_SECRET_KEY`
- `DATABASE_PASSWORD`
- `DJANGO_ALLOWED_HOSTS` (include server IP / future domain)
- `CSRF_TRUSTED_ORIGINS` / `CORS_ALLOWED_ORIGINS` (e.g. `http://SERVER_IP:3100`)
- `TAXYAR_HTTP_PORT=3100`
- `APP_PORT=8000` (keep unless Nginx upstream is changed)
- `DATABASE_NAME` / `DATABASE_USER` (defaults `taxyar`)
- `APP_ENV=production`, `DEBUG=false`, `DJANGO_DEBUG=false`
- `COOKIE_SECURE=false` until HTTPS terminates in front
- `ENABLE_DEVELOPMENT_COUPONS=false`
- `ENABLE_BATAX100_COUPON=false` unless intentionally enabling the production promotion
- Optional: `OPENAI_API_KEY`, `RAG_LIVE_ENABLED` (keep `false` unless intentional paid calls)

`DATABASE_HOST` is overridden by Compose to `taxyar-db`.

### Explicitly enabling BATAX100 in production

`ENABLE_DEVELOPMENT_COUPONS` must remain `false` in production. BATAX100 has a separate, default-off production gate. To enable it, update the VPS `.env`:

```dotenv
ENABLE_DEVELOPMENT_COUPONS=false
ENABLE_BATAX100_COUPON=true
```

Then update and recreate the API service:

```bash
git fetch origin
git checkout main
git pull --ff-only origin main
docker compose -p taxyar -f docker-compose.yml --env-file .env config --quiet
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d --build taxyar-api
docker compose -p taxyar -f docker-compose.yml --env-file .env exec -T taxyar-api python manage.py seed_batax --production-coupon
docker compose -p taxyar -f docker-compose.yml --env-file .env ps
```

The API entrypoint runs `seed_batax --production-coupon` when the flag is true. That idempotently creates/updates BATAX100 as an active, non-development 100% discount for the Pro plan, with no start/expiry date or global redemption cap and a one-redemption-per-user limit. Any authenticated user who has not previously redeemed it is eligible; there is no separate allowlist. Re-running the seed restores these canonical terms. Turning the flag off blocks redemption immediately, even if the coupon row remains in the database.

Verify the live database read-only:

```bash
docker compose -p taxyar -f docker-compose.yml --env-file .env exec -T taxyar-api python manage.py shell -c "from apps.billing.models import DiscountCode; print(list(DiscountCode.objects.filter(code='BATAX100').values('code', 'discount_percent', 'is_active', 'development_only', 'starts_at', 'expires_at', 'max_redemptions', 'max_redemptions_per_user', 'applicable_plan__code')))"
```

With the flag disabled (the default), a seeded production BATAX100 row is rejected. Do not enable this unlimited global 100% promotion unless its distribution to eligible users is intentional.

## 5. Docker architecture and ports

```text
HOST :3100
  ↓
taxyar-web :80 (Nginx)
  ├── /        → React SPA
  ├── /api/*   → taxyar-api:8000
  └── /admin/* → taxyar-api:8000
                   ↓
                taxyar-db:5432 (internal only)
```

| Role | Host | Container |
|------|------|-----------|
| Public web | **3100** | `taxyar-web` → **80** |
| API | not published | `taxyar-api` → **8000** |
| Postgres | not published | `taxyar-db` → **5432** |

Do **not** use host `3000` or `8080` for TaxYar. Do **not** share BrandHub/Tivan containers, DBs, or volumes.

Compose project name: **`taxyar`**  
Network: **`taxyar_net`**  
Containers: **`taxyar-web`**, **`taxyar-api`**, **`taxyar-db`**

Production must use the base file only (skip the local override):

```bash
docker compose -p taxyar -f docker-compose.yml --env-file .env …
```

`docker-compose.override.yml` is for local demos (loopback tooling ports). On the VPS, always pass `-f docker-compose.yml` so override ports are not published.

## 6. Standard deployment (update)

```bash
ssh <user>@<vps>
cd /var/www/taxyar

git fetch origin
git checkout main
git pull origin main

# Review .env if new variables appeared in .env.production.example

docker compose -p taxyar -f docker-compose.yml --env-file .env build
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d

docker compose -p taxyar -f docker-compose.yml ps

curl -fsS http://127.0.0.1:3100/api/health/live/
curl -fsS http://127.0.0.1:3100/api/health/ready/
```

Then open `http://SERVER_IP:3100`.

### Logs and restart

```bash
docker compose -p taxyar -f docker-compose.yml logs -f --tail=200 taxyar-api
docker compose -p taxyar -f docker-compose.yml logs -f --tail=100 taxyar-web
docker compose -p taxyar -f docker-compose.yml restart taxyar-api
```

### Stop (safe — keeps volumes)

```bash
docker compose -p taxyar -f docker-compose.yml down
```

**Never** use `docker compose down -v` in normal operations. That deletes `taxyar_postgres_data` and `taxyar_chroma_data`.

## 7. Database migrations

`taxyar-api` entrypoint (`backend/entrypoint.py`) already runs on every container start:

1. `python manage.py migrate --noinput`
2. `python manage.py seed_batax` (and optional `--development` only if `ENABLE_DEVELOPMENT_COUPONS` is true)
3. `python manage.py collectstatic --noinput`
4. then `exec` Gunicorn

You do **not** need a separate migrate step for a normal deploy. For a one-off shell:

```bash
docker compose -p taxyar -f docker-compose.yml exec taxyar-api python manage.py migrate --noinput
```

Do not connect TaxYar to BrandHub/Tivan Postgres. Do not expose `5432` on the host in production.

## 8. RAG / Chroma persistence

- Volume: **`taxyar_chroma_data`** → `/app/storage/chroma` in `taxyar-api`
- Corpus / embeddings are **not** assumed to be in Git (`data/processed/*` is ignored except `.gitkeep`)
- `docker compose down` keeps the volume
- `docker compose down -v` **destroys** it
- Fresh VPS: restore or ingest Chroma data before expecting production RAG answers
- Do not auto-populate or delete production RAG data during deploy

Backup/restore is an operator task (volume snapshot or project ingest scripts). See also `docs/DOCKER_SETUP.md`.

## 9. Health checks

| Check | URL |
|-------|-----|
| Liveness | `http://127.0.0.1:3100/api/health/live/` |
| Readiness (DB + chroma path) | `http://127.0.0.1:3100/api/health/ready/` |
| SPA | `http://127.0.0.1:3100/` |

Docker healthchecks hit **internal** ports (`taxyar-api:8000`, `taxyar-web:80`), not host `3100`.

## 10. Rollback (no volume wipe)

```bash
cd /var/www/taxyar
git fetch origin
git log --oneline -10          # pick a known-good commit on main
git checkout <good-commit-sha> # or: git reset --hard <sha> on the VPS deploy clone only

docker compose -p taxyar -f docker-compose.yml --env-file .env build
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d

curl -fsS http://127.0.0.1:3100/api/health/live/
```

Prefer reverting via Git commit on `main` and redeploying. Do **not** remove volumes to “fix” a bad release.

To return the checkout to latest production:

```bash
git checkout main
git pull origin main
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d --build
```

## 11. Future GitHub Actions (optional — not configured)

There is **no** Actions workflow in this repo today. Prefer the manual flow above until secrets and SSH are ready.

If you add deploy automation later, it should:

- trigger only on `main`
- use GitHub Secrets (SSH key, host, user) — never print them
- SSH to the VPS and run only TaxYar compose commands under `/var/www/taxyar`
- never run `down -v`, never touch BrandHub/Tivan, never delete volumes

Required secrets (when you implement it): e.g. `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY`.

## 12. Troubleshooting

| Symptom | Check |
|---------|--------|
| Port already allocated | Another process on `3100`; TaxYar must not use `3000`/`8080` |
| API unhealthy | `docker compose … logs taxyar-api`; DB password; migrate errors |
| Ready 503 | Postgres connectivity; `DATABASE_*` in `.env` |
| RAG empty / weak | Chroma volume empty — restore/ingest; `RAG_LIVE_ENABLED` / API key |
| CSRF / login cookie issues | `CSRF_TRUSTED_ORIGINS`, `DJANGO_ALLOWED_HOSTS`, `COOKIE_SECURE` vs HTTP |
| Wrong stack affected | Always use `-p taxyar -f docker-compose.yml` |

## 13. Safety checklist

- [ ] Only TaxYar Compose project `taxyar`
- [ ] Host port `3100` only for public ingress
- [ ] Postgres and API not published on the host
- [ ] No BrandHub/Tivan volumes or DB credentials
- [ ] No `down -v` during routine deploys
- [ ] Real `.env` only on the VPS
- [ ] Deploy from `main`
