# TaxYar API (`/api/v1/`)

Auth uses short-lived Bearer access tokens plus HttpOnly refresh cookies (`batax_refresh`) with CSRF on cookie mutations.

## Auth

- `POST /api/v1/auth/register/`
- `POST /api/v1/auth/login/`
- `POST /api/v1/auth/refresh/`
- `POST /api/v1/auth/logout/`
- `GET|PATCH /api/v1/auth/me/`
- `GET /api/v1/auth/csrf/`

## Chat

- `GET|POST /api/v1/conversations/`
- `GET|PATCH|DELETE /api/v1/conversations/{id}/`
- `GET|POST /api/v1/conversations/{id}/messages/` (requires `idempotency_key`)
- `GET /api/v1/assistant/requests/{id}/`

## Wallet / plans / checkout

- `GET /api/v1/wallet/`
- `GET /api/v1/wallet/transactions/`
- `GET /api/v1/plans/`
- `GET /api/v1/subscription/`
- `POST /api/v1/checkout/preview/`
- `GET|POST /api/v1/orders/`
- `GET /api/v1/orders/{id}/`

## Health

- `GET /api/health/live/`
- `GET /api/health/ready/`

Errors return `{ code, message, details }` with Persian `message`.
