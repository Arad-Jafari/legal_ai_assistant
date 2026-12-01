# TaxYar (تکس یار) MVP Demo Runbook (Phase 10)

Controlled local demonstration only. Not a public production deployment checklist.

**Readiness:** `READY_FOR_CONTROLLED_MVP_DEMO` (see `docs/PHASE_10_MVP_COMPLETION_REPORT.md`).

## 0. Preconditions

- `.env` present with required secrets (never share in demos).
- `PRO_PLAN_COINS=4000`, `FREE_PLAN_COINS=400`, `TAX_COIN_MESSAGE_COST=100`.
- `ENABLE_DEVELOPMENT_COUPONS=true` only for local/demo; never for production.
- Docker Desktop running.
- Volumes `legal_ai_assistant_postgres_data` and `legal_ai_assistant_chroma_data` preserved.

## 1. Start the application

```powershell
docker compose config --quiet
docker compose up -d
docker compose ps
```

Expected published ports (loopback):

- Frontend: `127.0.0.1:8080`
- Backend (optional host access): `127.0.0.1:8000`
- Postgres (optional host access): `127.0.0.1:5432`

If plans were previously seeded with an outdated Pro allocation, refresh plan rows only (does not change existing wallets):

```powershell
docker compose exec backend python manage.py seed_batax --development
```

## 2. Health

```powershell
curl http://127.0.0.1:8080/
curl http://127.0.0.1:8000/api/health/live/
curl http://127.0.0.1:8000/api/health/ready/
```

## 3. ChromaDB integrity

```powershell
docker compose exec backend python -m scripts.check_vector_store --require-complete
```

Expect: `2661` records, status `COMPLETED`, collection `iranian_legal_qwen3_embedding_8b_v1`.

## 4. Open the app

Browser: [http://localhost:8080](http://localhost:8080)

## 5. Register a synthetic demo account

Use a throwaway email such as `demo+YYYYMMDD@example.com`.

Confirm Free plan wallet shows **۴۰۰** Tax Coins after registration.

## 6. Homepage / welcome

Show Persian RTL brand, authenticated welcome (“چطور می‌تونم کمکت کنم؟”), composer cost **۱۰۰**.

## 7. Chat chrome (UI acceptance)

Confirm:

- Tax Coin chip on the **left** of the header (independent of account menu)
- Account controls on the **top right**
- Conversation history + **گفتگوی جدید** on the **left** sidebar
- User messages physically aligned to the **right**
- Persistent header/sidebar; conversation area scrolls independently

## 8. ThinkingJudge

Send one authenticated question. Confirm ThinkingJudge appears only while the request is in flight, then disappears on completion/failure.

## 9–10. Validated answer + legal references

Preferred demo questions (corpus-supported; not a legal accuracy benchmark):

1. `تاجر چه کسی است؟`
2. `ماده ۱۹۰ قانون مدنی را توضیح بده.`
3. `قرارداد خصوصی تحت چه شرایطی اعتبار قانونی دارد؟` (may hit citation mismatch detector — have a backup question)

Point out:

- Inline `[Sn]` citations
- Section **مستندات و مواد قانونی** from application-owned metadata
- Legal verification warnings

## 11. Tax Coin deduction

After one successful billable answer, wallet should drop by **۱۰۰** (e.g. ۴۰۰ → ۳۰۰).

## 12. Pro development coupon

Pricing → Pro → checkout preview with `BATAX100` → complete development checkout.

Expect active Pro plan and wallet **۴۰۰۰** Tax Coins (set-on-upgrade policy — replaces available balance; does not add remaining Free coins).

Pricing and Account pages should show Pro allocation **۴٬۰۰۰** from the API (not hard-coded marketing alone).

## 13. Persistence

Refresh the page; reopen conversation history; confirm messages and citations remain.

## 14. Known legal limitations (say out loud)

- AI legal information assistant, not a licensed lawyer
- Limited corpus coverage (current indexed set: 2661 records)
- Sources not comprehensively verified for current validity
- Citation ID validity ≠ semantic entailment ≠ legal correctness
- Questions may be processed by the configured external AI provider

## 15. Stop safely

```powershell
docker compose stop
# Do NOT use: docker compose down -v
```

## Live evaluation (completed under owner authorization)

Pilot cases: `evaluation/cases/prompt_quality_live_pilot.jsonl` (8 cases).

Budget used (authorized max 8/8):

- 7 CLI cases via `scripts/run_prompt_quality_pilot.py --live` with retries forced to 0
- 1 website E2E billable question (case a) within the same generation budget
- Report: `storage/evaluation/rag/prompt_quality_live_pilot_latest.json`
- Summary: `storage/evaluation/rag/phase10_live_eval_summary.json`

Example re-run command (requires new owner spend authorization):

```powershell
docker compose exec -T backend python -m scripts.run_prompt_quality_pilot --live --limit 8 --dataset /app/evaluation/cases/prompt_quality_live_pilot.jsonl --report-path /app/storage/evaluation/rag/prompt_quality_live_pilot_latest.json
```

(Copy the dataset into the container or bind-mount if the image does not include `evaluation/`.)

Do not spend additional provider credits without new authorization.
