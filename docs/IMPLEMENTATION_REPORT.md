# Implementation Report — Phases 8, 9, 10 (تکس یار / TaxYar)

## A. Previous Phase Verification

| Check | Exit | Result |
|---|---:|---|
| RAG unittest | 0 | 172 OK |
| Vector store | 0 | 2661 stored, 0 missing |
| Corpus SHA-256 | — | `8ef6084c…` unchanged |
| Query instruction | — | `58b87c90…` |
| System prompt | — | `f28fadd0…` |
| Similarity threshold | — | unset |
| Models | — | Qwen embedding 8B + 30B instruct preserved |

## B. Implementation Summary

### Created

- `backend/` Django 5.2.19 + DRF 3.15.2 + SimpleJWT apps: accounts, wallet, subscriptions, billing, chats, assistant
- `frontend/` Vite React 19 + TypeScript + Tailwind 4 + Vazirmatn RTL SPA
- `docker-compose.yml`, Dockerfiles, Nginx config
- `docs/*`

### Modified

- Root `README.md`, `.env.example`, `.gitignore`, `ai/__init__.py` (lazy imports)

### Key decision

Django settings package named **`batax_site`** (not `config`) to avoid shadowing root `config.py`.

## C. Django Backend

- Custom email user, JWT access + HttpOnly refresh cookie + CSRF
- Atomic Free registration → wallet 400 + plan activation
- Reservation/finalize Tax Coin workflow around mocked/live RAG
- Plans Free/Pro, BATAX100 development coupon, zero-cost checkout only
- Conversation/message/citation persistence; ownership filters
- Health live/ready endpoints
- Tests: 14 Django tests OK (1 concurrency test skipped without PostgreSQL)

## D. Tax Coin

- Cost 100 / Free 400 / Pro 4000
- Billable: ANSWERED + substantive PARTIAL_EVIDENCE
- Release on abstention/errors/invalid citations
- First upgrade sets balance to Pro allocation (4000; auditable)

## E. Frontend

- Persian-first RTL, Vazirmatn bundled via `@fontsource/vazirmatn`
- Routes: `/`, `/login`, `/register`, `/chat`, `/pricing`, `/checkout/:plan`, `/account`, `/wallet`, `/privacy`
- Guest pending question via `sessionStorage`
- typecheck/test/build: exit 0

## F. Docker

- Compose validated (`docker compose config --quiet` = 0 with env)
- **Image build blocked**: Docker Desktop engine not running (`dockerDesktopLinuxEngine` pipe missing)
- Chroma init helper: `scripts/init_chroma_volume.ps1`

## G. Testing

- RAG 172 OK
- Django 14 OK (1 skipped)
- Frontend 2 OK + production build OK
- Docker build: **BLOCKED BY ENVIRONMENT**
- Browser E2E / compose up / persistence restart: **NOT EXECUTED**
- Paid live web inference: **NOT EXECUTED**

## H–I. Security & Business Rules

See `docs/SECURITY.md` and `docs/BILLING_AND_TAX_COINS.md`.

## J. Acceptance (condensed)

Backend/frontend offline criteria largely **IMPLEMENTED AND VERIFIED**.  
Docker runtime, PostgreSQL concurrency, browser E2E, live RAG web: **PENDING / BLOCKED**.

## K. Owner commands

```powershell
# Install
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend; npm install

# Backend local
cd backend
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py seed_batax --development
..\.venv\Scripts\python.exe manage.py createsuperuser
..\.venv\Scripts\python.exe manage.py runserver 8000

# Frontend local
cd frontend; npm run dev

# Docker (daemon required)
$env:DATABASE_PASSWORD='...'; $env:DJANGO_SECRET_KEY='...'
docker compose build
.\scripts\init_chroma_volume.ps1
docker compose up -d
docker compose exec backend python -m scripts.check_vector_store --require-complete

# Live inference (owner only)
# set RAG_LIVE_ENABLED=true in .env then restart backend
```

## L. Access URLs

- Local Vite: `http://localhost:5173`
- Docker Nginx (configured): `http://localhost:8080`
- Admin: `http://localhost:8080/admin/` (or `:8000/admin/` locally)

## M. Readiness

| Area | Status |
|---|---|
| Django backend | Offline complete |
| React Persian UI | Offline complete |
| Tax Coin accounting | Offline verified (SQLite) |
| Docker images | Config OK; build blocked (no daemon) |
| Live RAG in web | Pending owner enablement |
| Production / payments / legal review | Not ready |
