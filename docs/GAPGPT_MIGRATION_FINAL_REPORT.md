# GapGPT Migration — Final Report

Date: 2026-12-02  
Status: **Code + V3 artifact ready for manual review/commit.** No git commit/push or production deploy was performed by the agent.

## Acceptance snapshot

| Criterion | Result |
| --- | --- |
| Generation uses GapGPT | Pass (`qwen3.6-35b-a3b`) |
| Embeddings use GapGPT | Pass (`gemini-embedding-001`, 3072-d) |
| OpenRouter absent from active path | Pass |
| 3856 Gemini embeddings | Pass |
| V3 packaged under `deployment/knowledge/v3/` | Pass |
| Clean-volume restore | Pass |
| V2 preserved | Pass (`deployment/knowledge/v2/` intact) |
| Persian retrieval | Pass |
| Root unit tests | Pass (`206`) |
| Django API tests | Pass (`19`, `1` skipped) |
| Secrets not committed | Pass (`.env` gitignored; key not in tracked files) |
| No agent git commit/push | Pass |

## Verified GapGPT API

| Item | Value |
| --- | --- |
| Base URL | `https://api.gapgpt.ir/v1` |
| Alt CDN | `https://api.gapapi.com/v1` |
| Auth | Bearer `GAPGPT_API_KEY` |
| Chat | `POST /v1/chat/completions` |
| Embeddings | `POST /v1/embeddings` |
| Catalog | `GET /v1/models` |
| LLM ID | `qwen3.6-35b-a3b` |
| Embedding ID | `gemini-embedding-001` |
| Measured embedding dims | **3072** |
| Configurable dims via OpenAI path | Not used (undocumented on GapGPT) |

Note: `qwen3.6-35b-a3b` emits `reasoning` / `reasoning_content` before final `content`. Default `LLM_MAX_OUTPUT_TOKENS` is **4096** so reasoning tokens are less likely to exhaust the budget before JSON content is emitted. Nonempty truncated answers still map to `INCOMPLETE_GENERATION`.

## Dataset / V3 packaging

| Item | Value |
| --- | --- |
| Dataset | `data/processed/legal_rag_all.jsonl` |
| Dataset SHA256 | `3776c0b5560e6d07c0a2469903ba9f8279f99954c61685e12d17cebdc10ad07b` |
| Records | `3856` |
| Collection | `iranian_legal_gemini_embedding_001_v3` |
| Path | `storage/chroma/v3` → Docker `/app/storage/chroma/v3` |
| Distance | cosine |
| Archive SHA256 | `3182a1f78205c5bb132fcd27f5e6805528d72a59b9b7ecd11a561d072f81bc3f` |
| Archive bytes | `54786279` (~52.2 MiB) |
| Parts | `chroma_v3.tar.gz.part-000`, `.part-001` |

## Embedding usage / cost

Across resumed live ingest runs:

| Metric | Value |
| --- | --- |
| Total embedding tokens reported | `78661 + 399159 = 477820` |
| Estimated cost @ `$0.15 / 1M` | ~`$0.0717` |
| Cost ceiling used in ingest accounting | `$0.20 / 1M` → ~`$0.0956` combined ceiling estimate |

## Test results

- Root suite: **206 OK**
- Django `tests.test_api`: **19 OK (1 skipped)** on SQLite
- Live catalog: LLM + embedding models present
- Live embedding probe: dims **3072**
- Live generation smoke: non-empty JSON content from `qwen3.6-35b-a3b`
- Persian retrieval (3 queries): relevant civil/tax/commerce hits, dims match
- Clean restore via `scripts/initialize_knowledge_base.py` into empty runtime: **initialized / 3856**

Docker image rebuild was not executed in this environment (Docker CLI not verified available). Compose/Dockerfile wiring was updated for V3 seed restore.

## V2 rollback

1. Keep `deployment/knowledge/v2/` (already present).
2. Set `KNOWLEDGE_VERSION=v2`, `KNOWLEDGE_SEED_DIR=/app/knowledge_seed/v2`,
   `CHROMA_PATH=/app/storage/chroma/v2`, V2 collection / Qwen embedding / 4096-d.
3. Existing `/app/storage/chroma/v2` is never deleted by V3 init.

## Production deploy (manual)

On the VPS `.env` (do **not** commit):

```env
GAPGPT_API_KEY=<already configured on VPS>
GAPGPT_BASE_URL=https://api.gapgpt.ir/v1
OPENAI_BASE_URL=https://api.gapgpt.ir/v1
AI_PROVIDER=gapgpt
```

Then:

```bash
git pull --ff-only origin main
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d --build
```

Optional ArvanCloud mirror:

```bash
docker compose -p taxyar -f docker-compose.yml --env-file .env build --build-arg BASE_IMAGE=docker.arvancloud.ir/library/python:3.12-slim
```

## Security

- Active code path has no `openrouter.ai` / `OPENROUTER_API_KEY`.
- Local GapGPT key stored only in gitignored `.env`.
- Because the key was pasted into chat, **rotate it in the GapGPT panel after deploy** and update the VPS `.env`.

## Files to review and stage

Modified:

- `config.py`
- `ai/api_client.py`
- `ai/llm_client.py`
- `ingest.py`
- `rag/embedder.py`
- `rag/ingestion.py`
- `rag/knowledge_base.py`
- `rag/manifest.py`
- `scripts/check_provider.py`
- `scripts/initialize_knowledge_base.py`
- `scripts/package_knowledge_base.py`
- `scripts/write_activation.py`
- `backend/Dockerfile`
- `backend/tests/test_api.py`
- `docker-compose.yml`
- `.env.example`
- `.env.production.example`
- `docs/PRODUCTION_KNOWLEDGE_BASE_DEPLOYMENT.md`
- `evaluation/cost_estimator.py`
- `data/evaluation/rag_evaluation_manifest.json`
- all updated `tests/*` listed in `git status`

Created:

- `deployment/knowledge/v3/` (README, manifest, SHA256SUMS, archive parts)
- `docs/GAPGPT_MIGRATION_AUDIT.md`
- `docs/GAPGPT_MIGRATION_FINAL_REPORT.md`
- `scripts/build_v3_knowledge_base.py`
- `tests/test_gapgpt_migration.py`

Do **not** stage:

- `.env`
- `storage/`
