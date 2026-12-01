# Docker setup

## Services

- `postgres` — private network, persistent volume
- `backend` — Django/Gunicorn, mounts `chroma_data`
- `frontend` — Nginx serving SPA + reverse proxy `/api` `/admin`

Public URL (default): `http://127.0.0.1:8080` (loopback-bound for controlled demos)

Published host ports (override + frontend):

- `127.0.0.1:8080` → frontend nginx
- `127.0.0.1:8000` → backend (optional host tooling)
- `127.0.0.1:5432` → Postgres (optional host tooling; keep off LAN/WAN)

Internal Docker DNS (`postgres`, `backend`) is unchanged.

## Commands

```powershell
docker compose config --quiet
docker compose build
docker compose up -d
docker compose ps
docker compose logs backend
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py seed_batax --development
docker compose exec backend python -m scripts.check_vector_store --require-complete
```

## Chroma migration

1. Stop host writers and any running `backend` container.
2. Preflight (no copy, no volume mutation):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\init_chroma_volume.ps1 -Preflight
```

3. After reviewing the preflight report, execute the copy:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\init_chroma_volume.ps1 -Execute
```

4. Verify inside the backend container (required before claiming success):

```powershell
docker compose up -d backend
docker compose exec backend python -m scripts.check_vector_store --require-complete
```

Expect `stored=2661`, `missing_ids=[]`, `status=COMPLETED`, dims `4096`, metric `cosine`, unchanged dataset/query fingerprints.

The script never re-embeds, never deletes the host DB, and never overwrites a populated Docker volume. Never run `docker compose down -v` casually.

## Live inference

Set `RAG_LIVE_ENABLED=true` and provide `OPENAI_API_KEY` in `.env`. Do not enable paid calls unintentionally.
