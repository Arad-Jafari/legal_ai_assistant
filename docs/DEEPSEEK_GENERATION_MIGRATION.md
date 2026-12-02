# Optional DeepSeek generation selection

This change adds `gapgpt-deepseek-v4.1-flash` to the exact generation-model
allowlist while retaining `qwen3.6-35b-a3b` as the default and rollback model.
No production environment file has been changed. Compose now reads
`${LLM_MODEL:-qwen3.6-35b-a3b}` instead of overriding every environment selection
with a hardcoded Qwen identifier. An existing LLM_MODEL in the deployment shell
or .env takes effect when the container is recreated; review it before deployment.

Both models use the same GapGPT client, JSON-object request, parser, generator,
strict citation validation, statuses, timeout (120 seconds), SDK retries (2), and
output budget (4096). No thinking-control parameters are added. Existing 400/422
response-format fallback is unchanged; evaluation must record its use. Offline
tests establish request wiring and local validation, not live model compatibility.

`evaluation/deepseek_comparison.json` is an isolated experiment specification,
not an executable runner. It is disabled and has no authorized spending limit.
It covers six requested cases and requires frozen identical evidence/prompts,
no embedding requests, and no database writes. Freeze evidence and obtain a
spending cap before implementing/running the paid evaluation. Live availability
on the existing endpoint, JSON-mode behavior, reasoning mode, actual latency,
cost, and expert legal quality remain unverified. No production switch should
occur solely because mocked tests pass. Existing generic cost-estimation defaults
are Qwen rates; candidate evaluations must supply separately verified model rates
and label estimates rather than treating those defaults as DeepSeek charges.

After live acceptance and owner approval, the production selection is:

```env
LLM_MODEL=gapgpt-deepseek-v4.1-flash
```

After publishing this code, recreate the API service to apply the selected model:

```bash
cd /var/www/taxyar
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d --build --no-deps taxyar-api
curl -fsS http://127.0.0.1:3100/api/health/live/
curl -fsS http://127.0.0.1:3100/api/health/ready/
```

Rollback: restore `LLM_MODEL=qwen3.6-35b-a3b` and recreate the same API service.
No embedding changes, knowledge-base migration, re-ingestion or database rollback
is needed for either selection. Neither selection alters Gemini Embedding 001,
3072 dimensions, the V3 collection, retrieval thresholds, source documents,
authentication or wallet/billing architecture. No deployment command was executed.
