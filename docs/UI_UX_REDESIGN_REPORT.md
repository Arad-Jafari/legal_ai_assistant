# TaxYar Final MVP UI/UX Redesign Report

## Previous layout problems

- Conversation sidebar was physically on the **right** (`right-0`) under RTL.
- Account/wallet/pricing used a separate `PublicHeader` and dropped chat navigation.
- Tax Coin balance was a plain muted header text, easy to miss.
- Authenticated empty chat used a tiny «با» tile, not a homepage-like welcome.
- Whole-page scrolling competed with the chat stream.
- ThinkingJudge SVG was ~64px and easy to overlook; reduced-motion could neutralize enter animation without a forced visible opacity.
- Account page was a single tight card without plan-upgrade structure.

## Shared application shell

`AppShell` provides physical LTR chrome:

- Left conversation sidebar (collapsible; mobile overlay)
- Persistent header: gold coin chip (left) + account menu (right)
- Independently scrolling content / flush chat pane
- Optional right legal sources panel

Used by chat, account, wallet, checkout, and authenticated pricing/privacy.

## Message alignment & ThinkingJudge

- User bubbles: physical right, `dir="rtl"`, teal surface (`data-testid="user-message"`).
- Assistant: TaxYar logo avatar + full-width readable card + citation cards.
- **ThinkingJudge root cause:** undersized illustration + low-contrast pending row + scroll timing; enter animation was also neutralized under `prefers-reduced-motion` without guaranteeing opacity.
- **Fix:** ~112–176px illustration, high-contrast pending card, `opacity: 1 !important` under reduced motion, scroll-into-view on mount. Lifecycle still tied to `submitting` only (no extra API / no coin spend).

## Account / plans / sources

- Account dashboard: profile, wallet summary, Free/Pro cards, upgrade → `/checkout/pro`, BATAX100 note, no fake downgrade.
- Wallet/pricing/checkout share the shell.
- Right panel lists message-validated citation metadata only; closed by default.

## Automated tests

| Command | Exit | Notes |
| --- | --- | --- |
| `npm run typecheck` | 0 | |
| `npm run test` | 0 | **29** passed (was 26) |
| `npm run lint` | 0 | warnings only |
| `npm run build` | 0 | JS ~351 kB / CSS ~46 kB gzip-reported |

## Docker

```text
docker compose build frontend
docker compose up -d --no-deps --force-recreate frontend
```

Backend/Postgres untouched. Volumes preserved.

## Browser verification (localhost:8080)

Verified: public homepage, authenticated welcome (`چطور می‌تونم کمکت کنم؟`), conversation with right-aligned user message, sources panel, collapsed sidebar, account dashboard with upgrade link, gold header coin chip.

Screenshot samples:

- `docs/ui-screenshots/03-conversation-user-right.png`
- `docs/ui-screenshots/07-sources-panel-collapsed-sidebar.png`
- Additional Cursor browser captures under AppData `browser-screenshots/`

Paid live inference was **not** used for ThinkingJudge screenshots; pending state is covered by Vitest delayed-mock lifecycle tests.

## Remaining limitations

- First-page-only conversation history pagination (unchanged).
- In-flight recovery after hard refresh (unchanged).
- ThinkingJudge visual pending state not re-shot with a live paid request.
- Mobile virtual-keyboard edge cases may still need device QA.
- Auth bootstrap still shows a brief full-page «در حال بارگذاری...» on hard navigations.
