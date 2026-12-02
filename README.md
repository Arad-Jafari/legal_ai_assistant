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

## Quick start (local)

```powershell
# Backend
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py seed_batax --development
..\.venv\Scripts\python.exe manage.py runserver 8000

# Frontend (other terminal)
cd frontend
npm install
npm run dev
```

App (Vite): `http://localhost:5173` · API proxy to `:8000`

## Docker

Isolated Compose project `taxyar` on host port **3100** (not BrandHub `3000` / Tivan `8080`).

```bash
cp .env.example .env   # set DATABASE_PASSWORD and DJANGO_SECRET_KEY
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d --build
```

App: `http://localhost:3100` · Health: `http://localhost:3100/api/health/live/`

See `docs/DOCKER_SETUP.md`. Internal package names (e.g. `batax_site`, `seed_batax`, coupon `BATAX100`) are preserved intentionally.

## Brand

- Persian: **تکس یار**
- English: **TaxYar**
- Product: دستیار هوشمند حقوقی، مالی و مالیاتی
