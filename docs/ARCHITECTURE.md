# TaxYar Architecture

## Product

تکس یار (TaxYar) is a Persian-first experimental legal/financial RAG assistant.

## Layers

1. **RAG core** (`ai/`, `rag/`, `prompts/`, root `config.py`) — framework-independent.
2. **Django API** (`backend/`) — accounts, chats, wallet, subscriptions, billing, assistant adapter.
3. **React UI** (`frontend/`) — Persian RTL Vite SPA.
4. **Docker** — postgres + backend + nginx frontend on port 8080.

## Django package naming

Django settings live in `backend/batax_site/` to avoid colliding with repository-root `config.py`. Internal package/volume names retain the historical `batax` identifier intentionally.

## RAG concurrency

`LegalAssistant` is serialized with a process-local lock. Compose runs **one** Gunicorn worker. Do not claim horizontal Chroma scaling.
