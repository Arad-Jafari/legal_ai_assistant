# Production Knowledge Base Deployment

## Intended workflow

On the production host (`/var/www/taxyar`), after this change is on the branch production pulls:

```bash
git pull --ff-only origin main
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d --build
```

No SCP, no Release download, and no production-side embedding.

## What the image contains

The backend image now includes:

- application source
- `data/processed/legal_rag_all.jsonl`
- `data/processed/legal_rag_demo_candidates.jsonl` (rollback dataset)
- `deployment/knowledge/v2/` snapshot (`chroma_v2.tar.gz`, `manifest.json`, `SHA256SUMS`)
- `scripts/initialize_knowledge_base.py`
- `docker/kb-entrypoint.sh`

## Runtime layout

| Role | Path |
| --- | --- |
| Immutable seed in image | `/app/knowledge_seed/v2/` |
| Persistent volume | `taxyar_chroma_data` → `/app/storage/chroma` |
| Active V2 database | `/app/storage/chroma/v2/` |
| Preserved legacy V1 root files (if present) | `/app/storage/chroma/chroma.sqlite3` and sibling HNSW dirs |

Compose forces non-secret V2 settings even if an older production `.env` still lists V1 values:

- `CHROMA_PATH=/app/storage/chroma/v2`
- `COLLECTION_NAME=iranian_legal_qwen3_embedding_8b_v2`
- `DATA_PATH=data/processed/legal_rag_all.jsonl`
- `INGEST_EXPECTED_RECORDS=3856`

Secrets (`OPENAI_API_KEY`, Django/DB/JWT values, `RAG_LIVE_ENABLED`) continue to come from the server `.env`.

## Initialization behavior

`docker/kb-entrypoint.sh` runs as root only long enough to:

1. reconstruct/verify the archive checksums
2. restore into `/app/storage/chroma/v2.staging`
3. validate SQLite integrity, collection, count (`3856`), cosine space, HNSW files, dataset fingerprint
4. write `activation.json`
5. atomically rename staging to `v2`
6. chown the volume tree to UID `10001`
7. drop privileges and run the existing Django entrypoint

Repeated starts skip restore when V2 is already valid. Existing unknown databases are never deleted. Init failure keeps RAG readiness false.

## Health endpoints

- `GET /api/health/live/` — process liveness
- `GET /api/health/ready/` — PostgreSQL plus lightweight knowledge-base readiness (no paid API calls, no full re-hash)

## One-time prerequisites / caveats

1. Production must obtain a commit that contains the V2 snapshot and init wiring.
2. Preserve the production ArvanCloud Docker registry mirror without discarding the new Dockerfile:
   - The repo Dockerfile now accepts `BASE_IMAGE` (default `python:3.12-slim`).
   - On the VPS, set the mirror via Compose build args / env, for example:
     - `BASE_IMAGE=docker.arvancloud.ir/library/python:3.12-slim`
     - `docker compose -p taxyar -f docker-compose.yml --env-file .env build --build-arg BASE_IMAGE="$BASE_IMAGE"`
   - Do **not** replace the new Dockerfile with an old backup that lacks `knowledge_seed` / `kb-entrypoint.sh`.
3. `docker/kb-entrypoint.sh` must keep LF line endings and mode `0755` (Dockerfile sets `chmod 0755`).
4. First successful deploy into an empty Chroma volume performs automatic restore.
5. Confirm `RAG_LIVE_ENABLED=true` remains set in the server `.env` when live answers are desired.

## Rollback capability (important)

| Environment | V1 available? | How |
| --- | --- | --- |
| Local development | Yes | `storage/chroma/` + backup `storage/chroma_backups/chroma_backup_20261201_024515` |
| Git deployment artifact | **No V1 Chroma snapshot** | Only `deployment/knowledge/v2/` is shipped |
| Production volume (was empty) | **No usable V1 DB** | Changing env vars alone cannot revive V1 |

Production rollback to a working V1 collection requires separately restoring a V1 Chroma snapshot into the volume (for example from the developer machine backup) **before** pointing env back to V1. Until that snapshot is transferred under an approved procedure, production rollback means “disable/fix RAG or keep V2”, not “switch env to V1”.

Local Windows V1 remains available for developer rollback only.

## Git repository notes (manual owner operations)

Local origin currently inspected:

- `https://github.com/Arad-Jafari/legal_ai_assistant.git` @ `ca3bdf8` (+ uncommitted Phase 11 worktree)

Production has historically used:

- `git@github.com:ThisIsTest-User/legal_ai_assistant.git`

Safe manual integration (no force-push, no automatic remote rewrite):

1. Commit Phase 11 on the development machine to a review branch or `main` on the remote you control.
2. On a machine that can authenticate to **both** remotes, fetch production history and confirm a shared ancestor.
3. Fast-forward or merge the Phase 11 commit onto the production remote’s `main` without rewriting history.
4. On the VPS: `git pull --ff-only` from the remote the VPS already uses, then rebuild Compose.
5. Never `git push --force` to production `main`.

## Security limitations

- Private Git is not credential storage. Keep `.env` out of Git.
- The legal snapshot is sensitive operational data even though it is not an API key.
- Indexed content is not certified current law.
