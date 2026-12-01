# Security notes

- Passwords hashed by Django; never returned by serializers
- JWT access in memory (frontend); refresh in HttpOnly cookie
- CSRF required for cookie-authenticated refresh/logout
- Ownership enforced on conversations, messages, orders, AI requests, wallet
- Development coupons blocked when `ENABLE_DEVELOPMENT_COUPONS=false` / production
- OpenRouter credentials stay on backend only (no `VITE_` secret keys in frontend)
- `.env` is gitignored; commit only `.env.example`
- RAG calls serialized per process; no multi-worker Chroma claim
- Legal verification warnings preserved
- Do not log passwords, tokens, API keys, or full prompts by default

## Controlled local demonstration network

Compose publishes frontend/backend/Postgres to **loopback** (`127.0.0.1`) for local demos.
This is not a substitute for HTTPS, WAF, or production secret management.

## Remote / public hosting (not done in Phase 10)

Requires owner hosting details plus HTTPS, secret rotation, debug off, secure cookies,
rate limits, disabled development coupons, and non-public database ports.
This application has **not** undergone a penetration test.
