# Testing

## RAG (root)

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m scripts.check_vector_store --require-complete
```

## Django

Host SQLite (force empty `DATABASE_HOST` so `.env` does not select Postgres):

```powershell
cd backend
# PowerShell often drops empty env vars; use a tiny wrapper or cmd:
# set DATABASE_HOST=&& python manage.py test tests
..\.venv\Scripts\python.exe -c "import os,runpy,sys; from pathlib import Path; os.environ['DATABASE_HOST']=''; os.chdir(Path('.').resolve()); sys.argv=['manage.py','test','tests','-v','1']; runpy.run_path('manage.py', run_name='__main__')"
```

PostgreSQL concurrency test skips on SQLite. Run it inside Compose:

```powershell
docker compose exec backend python manage.py test tests.test_api.ConcurrentReservationTests -v 2 --keepdb
```

Uses isolated DB `test_batax` (not the application database). Prefer `--keepdb` if destroy races appear.

## Frontend

```powershell
cd frontend
npm run typecheck
npm run test
npm run lint
npm run build
```

## Docker

```powershell
docker compose config --quiet
docker compose build
docker compose exec backend python -m scripts.check_vector_store --require-complete
```

## Live evaluation (owner authorization required)

Pilot cases: `evaluation/cases/prompt_quality_live_pilot.jsonl`

Do not pass `--live` without an explicit spend budget approval.
See `docs/PHASE_10_MVP_COMPLETION_REPORT.md` §D and `docs/MVP_DEMO_RUNBOOK.md`.
