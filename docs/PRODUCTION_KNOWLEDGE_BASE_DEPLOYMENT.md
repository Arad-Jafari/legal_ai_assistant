# Production Knowledge Base Deployment (V3 / GapGPT)

## Intended workflow

On the production host (`/var/www/taxyar`), after this change is on the branch production pulls:

```bash
git pull --ff-only origin main
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d --build
```

No SCP, no Release download, and no production-side embedding during ordinary startup.

## What the image contains

The backend image includes:

- application source
- `data/processed/legal_rag_all.jsonl`
- `data/processed/legal_rag_demo_candidates.jsonl` (demo / rollback dataset)
- `deployment/knowledge/v2/` snapshot (rollback artifact)
- `deployment/knowledge/v3/` snapshot (active GapGPT / Gemini embeddings)
- `scripts/initialize_knowledge_base.py`
- `docker/kb-entrypoint.sh`

## Runtime layout

| Role | Path |
| --- | --- |
| Immutable V3 seed in image | `/app/knowledge_seed/v3/` |
| Immutable V2 seed in image | `/app/knowledge_seed/v2/` |
| Persistent volume | `taxyar_chroma_data` → `/app/storage/chroma` |
| Active V3 database | `/app/storage/chroma/v3/` |
| Preserved V2 database (if previously restored) | `/app/storage/chroma/v2/` |
| Preserved legacy V1 root files (if present) | `/app/storage/chroma/chroma.sqlite3` and sibling HNSW dirs |

Compose forces non-secret V3 / GapGPT settings even if an older production `.env` still lists V2 values:

- `AI_PROVIDER=gapgpt`
- `GAPGPT_BASE_URL=https://api.gapgpt.ir/v1`
- `CHROMA_PATH=/app/storage/chroma/v3`
- `COLLECTION_NAME=iranian_legal_gemini_embedding_001_v3`
- `EMBEDDING_MODEL=gemini-embedding-001`
- `EMBEDDING_DIMENSIONS=3072`
- `LLM_MODEL=qwen3.6-35b-a3b`
- `LLM_MAX_OUTPUT_TOKENS=4096` (thinking models spend completion budget on reasoning first)
- `KNOWLEDGE_VERSION=v3`
- `KNOWLEDGE_SEED_DIR=/app/knowledge_seed/v3`
- `DATA_PATH=data/processed/legal_rag_all.jsonl`
- `INGEST_EXPECTED_RECORDS=3856`

Secrets (`GAPGPT_API_KEY` preferred; `OPENAI_API_KEY` as GapGPT alias only), Django/DB/JWT values, and `RAG_LIVE_ENABLED` continue to come from the server `.env`.

Do **not** point `OPENAI_BASE_URL` at OpenRouter in production. Compose overrides the base URL to GapGPT.

## Initialization behavior

`docker/kb-entrypoint.sh` runs as root only long enough to:

1. reconstruct/verify the V3 archive checksums
2. restore into `/app/storage/chroma/v3.staging`
3. validate SQLite integrity, collection, count (`3856`), cosine space, HNSW files, dataset fingerprint, 3072 dimensions
4. write `activation.json`
5. atomically rename staging to `v3`
6. chown the volume tree to UID `10001`
7. drop privileges and run the existing Django entrypoint

Repeated starts skip restore when V3 is already valid. Existing databases (including V2) are never deleted. Init failure keeps RAG readiness false. No paid embedding calls occur during startup.

## Health endpoints

- `GET /api/health/live/` — process liveness
- `GET /api/health/ready/` — PostgreSQL plus lightweight knowledge-base readiness (no paid API calls, no full re-hash)

## One-time prerequisites / caveats

1. Production must obtain a commit that contains the **completed** V3 snapshot under `deployment/knowledge/v3/` and GapGPT wiring.
2. Set `GAPGPT_API_KEY` on the VPS `.env` (or keep the existing GapGPT credential already configured there).
3. Preserve the production ArvanCloud Docker registry mirror without discarding the Dockerfile:
   - The repo Dockerfile accepts `BASE_IMAGE` (default `python:3.12-slim`).
   - On the VPS: `BASE_IMAGE=docker.arvancloud.ir/library/python:3.12-slim`
4. `docker/kb-entrypoint.sh` must keep LF line endings and mode `0755`.
5. First successful deploy into an empty Chroma volume performs automatic V3 restore.
6. Confirm `RAG_LIVE_ENABLED=true` remains set in the server `.env` when live answers are desired.

## Rollback to V2

V2 remains packaged and restorable:

1. Point compose / env to `KNOWLEDGE_VERSION=v2`, `KNOWLEDGE_SEED_DIR=/app/knowledge_seed/v2`,
   `CHROMA_PATH=/app/storage/chroma/v2`, Qwen embedding model / 4096-d / V2 collection,
   and an OpenRouter-capable key **only if** you intentionally roll generation back off GapGPT.
2. Prefer keeping GapGPT generation while only rolling the knowledge version if V2 vectors are still present on the volume.
3. Existing `/app/storage/chroma/v2` is never deleted by V3 init.

## Git repository notes

The agent does not stage, commit, or push. After local review:

1. Stage the GapGPT / V3 files listed in the migration final report.
2. Commit and push to the remote production pulls from.
3. On the VPS: `git pull --ff-only origin main` then rebuild with compose as above.
