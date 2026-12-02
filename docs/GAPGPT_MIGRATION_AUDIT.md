# GapGPT Migration — Audit and API Facts

## Historical OpenRouter assumptions (removed from active path)

Previously:

- `config.py` hard-required `https://openrouter.ai/api/v1`, provider `openrouter`, Qwen embed 4096-d, Qwen3-30B.
- `ai/api_client.py` used OpenRouter catalog paths (`/key`, `/embeddings/models`).
- Compose / env examples pointed at OpenRouter and V2 Qwen collection.
- Query embedding used Qwen `Instruct:` prefix.
- Knowledge init / packaging targeted V2 (`iranian_legal_qwen3_embedding_8b_v2`, 4096-d).

## Active GapGPT path (current)

- Provider: `gapgpt` only (no OpenRouter fallback).
- Base URL: `https://api.gapgpt.ir/v1` (alt `https://api.gapapi.com/v1`).
- LLM: `qwen3.6-35b-a3b`
- Embedding: `gemini-embedding-001` at **3072** dimensions
- Collection: `iranian_legal_gemini_embedding_001_v3`
- Runtime path: `storage/chroma/v3` (`/app/storage/chroma/v3`)
- Query embedding: raw text (instruction prefix disabled)

## Preserved V2 facts (rollback)

- Dataset `legal_rag_all.jsonl`, SHA256 `3776c0b5560e6d07c0a2469903ba9f8279f99954c61685e12d17cebdc10ad07b`, 3856 records.
- Collection `iranian_legal_qwen3_embedding_8b_v2`, cosine, 4096-d.
- Artifact `deployment/knowledge/v2/` remains for rollback; runtime path `/app/storage/chroma/v2`.

## Verified GapGPT API (public docs, 2026-12-02)

| Item | Value |
| --- | --- |
| Base URL | `https://api.gapgpt.ir/v1` (alt CDN `https://api.gapapi.com/v1`) |
| Auth | `Authorization: Bearer <GAPGPT_API_KEY>` |
| Chat | `POST /v1/chat/completions` |
| Embeddings | `POST /v1/embeddings` |
| Models list | `GET /v1/models` |
| Generation ID (pricing page) | `qwen3.6-35b-a3b` |
| Embedding ID (pricing / OpenWebUI) | `gemini-embedding-001` |
| Default embedding dims | **3072** (Google MRL; OpenAI-compatible path returns default unless truncated) |
| Configurable dims via GapGPT OpenAI path | Not documented; do not pass `dimensions` unless verified |
| Embedding price (GapGPT list) | ~$0.15 / 1M input tokens |
| Generation price (GapGPT list) | ~$0.10 in / $0.90 out per 1M |
| Batch embedding | Supported by OpenAI-compatible API; GapGPT OpenWebUI examples use batch size 1 |
| Max input (Gemini Embedding 001, Google docs) | 2048 tokens |
| Usage reporting | OpenAI-compatible `usage` object when returned |

## Local credential status

- Local development machine may lack `GAPGPT_API_KEY`.
- Production VPS is expected to hold the GapGPT key (not read by the migration agent).
- Live V3 embedding of all 3856 records requires a GapGPT key before packaging `deployment/knowledge/v3/` archives.
