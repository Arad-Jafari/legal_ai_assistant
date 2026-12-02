# Phase 11 — Full Knowledge Base Expansion

## Summary

TaxYar V2 indexes the full approved legal dataset (`3856` records) into an isolated ChromaDB collection while preserving the original V1 demo collection (`2661` records).

Automated dataset validation is not professional legal review. Indexed records remain subject to existing `requires_review` and `legal_status` safeguards.

## Dataset audit

| Item | Value |
| --- | --- |
| Full dataset | `data/processed/legal_rag_all.jsonl` |
| Bytes | `5766476` |
| SHA256 | `3776c0b5560e6d07c0a2469903ba9f8279f99954c61685e12d17cebdc10ad07b` |
| Records | `3856` |
| Structural invalid | `0` |
| Duplicate IDs | `0` |
| Empty text | `0` |
| Parse errors | `0` |
| Demo dataset SHA256 | `8ef6084cd6371c9daa1de8e37e1393d29556a490ce6dcd89b2be84f673f87ec6` |
| Demo records | `2661` |
| Additional records | `1195` |

### Why the extra 1195 records were excluded from the demo set

Every additional record has `demo_candidate=false`. All full-dataset records also carry `requires_review=true` and `legal_status=unverified`.

Additional-record shape:

- `provision`: 999
- `amendment_notes`: 155
- `section` (no article number/label): 41

Dominant extra review flags include broken diacritic layout, historical/amendment content, and duplicate principle numbering. Shared demo IDs are byte-identical between the two JSONL files.

One identical-text pair exists with distinct IDs (`constitution-00124` / `constitution-00125`). Both were indexed; retrieval/citation safeguards remain responsible for cautious presentation.

### Categories retained in V2

- Clean enough for structural indexing: all `3856` records
- Duplicate/overlapping text: 1 pair / 2 IDs
- Extraction defects / layout artifacts: flagged via `review_flags`
- Ambiguous article attribution: 41 section records
- Historical / amendment notes: 155 `amendment_notes` plus related flags
- Requires legal review: all records (`requires_review=true`)
- Missing source PDFs: `data/raw/` contains only `.gitkeep`

Original JSONL bytes were not modified.

## Embedding ingestion

| Item | Value |
| --- | --- |
| Collection | `iranian_legal_qwen3_embedding_8b_v2` |
| Path | `storage/chroma_v2/` |
| Model | `qwen/qwen3-embedding-8b` |
| Dimensions | `4096` |
| Metric | cosine |
| Batch size | `16` |
| Logical batches | `241` |
| Logical API requests | `241` |
| Actual HTTP attempts | `241` |
| Max retries / request | `3` (`API_MAX_RETRIES`) |
| Prompt tokens | `849660` |
| Status | `COMPLETED` |
| Missing IDs | `0` |
| Duration | `1038.66` seconds |
| Configured rate estimate | `$0.0084966` at `$0.01 / 1M` |
| Ceiling estimate | `$0.0339864` at `$0.04 / 1M` |
| Approved hard stop | `$0.20` |
| Generation requests | none |

ChromaDB package version used for ingestion and packaging: `1.5.9`.

## V1 preservation

| Check | Result |
| --- | --- |
| Host path `storage/chroma/` | preserved |
| Collection `iranian_legal_qwen3_embedding_8b_v1` | `2661` embeddings |
| Backup `storage/chroma_backups/chroma_backup_20261201_024515` | present |
| Docker volume `legal_ai_assistant_chroma_data` | present and readable |

V2 was written only to `storage/chroma_v2/`.

## Deployment artifact

| Item | Value |
| --- | --- |
| Directory | `deployment/knowledge/v2/` |
| Archive | `chroma_v2.tar.gz` |
| Bytes | `45346886` (~43.3 MiB) |
| SHA256 | `78e9f651d72f1be078d3d8402ebc158e489ebcf41ca3aa45e2437747334b3e06` |
| Split parts | not required (under ordinary Git / GitHub soft limit) |
| Manifest | `manifest.json` |
| Checksums | `SHA256SUMS` |

## Application changes

- V2 defaults in `config.py`, `.env.example`, `.env.production.example`, and Compose environment overrides
- Automatic restore via `scripts/initialize_knowledge_base.py` and `docker/kb-entrypoint.sh`
- Readiness now requires a valid active knowledge base
- Infrastructure RAG failures persist a Persian assistant message and release Tax Coins
- Processed JSONL datasets and the immutable V2 snapshot are Git-trackable; secrets and live storage remain ignored

## Verification performed

- Offline dataset audit
- `python -m scripts.check_vector_store --require-complete` against V2
- Local empty-volume restore
- Local restore beside a preserved V1 root file
- Clean staging restore without `storage/`
- Linux container restore + Chroma open (`count=3856`, cosine)
- Offline unit tests for knowledge init / ingestion CLI / API client / config

## Pre-deployment acceptance (local)

Completed without additional paid embedding/generation calls:

- V2 count/status/hash/archive/idempotent init verified
- Offline RAG suite: 194 tests passed
- Django API suite against disposable Docker Postgres: core auth/billing/health/infra cases passed; one concurrent registration case flaked on rate limit
- Frontend: 43 tests passed; typecheck+build passed; lint warnings only (pre-existing style)
- Clean backend image build + empty Linux volume restore: ready with 3856 records; restart `already_active`
- Mocked chat with `RAG_LIVE_ENABLED=false`: assistant message returned, **0** coins charged
- Git trackability confirmed for datasets/archive/scripts; `.env`/live storage ignored
- No Git LFS pointer; archive ~43.25 MiB

## Limitations

- Original legal PDFs are unavailable in the repository
- Every record remains unverified against current law
- More records do not automatically improve answer quality
- Production `.env` secrets must not be overwritten; Compose now supplies non-secret V2 knowledge settings
- Production has **no shipped V1 Chroma snapshot**; local V1 preservation ≠ production V1 rollback
- Owner performs all Git publish/deploy operations manually
- No Phase 12 work was started
