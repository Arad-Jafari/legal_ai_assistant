# Phase 10 MVP Completion Report — تکس یار (TaxYar)

**Decision:** `READY_FOR_CONTROLLED_MVP_DEMO`

Not public-production ready. Controlled local MVP demo is authorized after owner live evaluation, Pro allocation correction to **4000**, UI verification, and billing regression.

---

## A. Owner business configuration correction (this pass)

Official TaxYar subscription rules (owner-authorized):

| Rule | Value |
| --- | --- |
| Free plan | **400** Tax Coins (4 billable messages) |
| Pro plan | **4000** Tax Coins (40 billable messages) |
| Cost per billable message | **100** Tax Coins |
| Development coupon | `BATAX100` |
| Upgrade policy | Unchanged set-on-first-upgrade (wallet set to Pro allocation; not additive) |

### Corrections applied

- Restored `PRO_PLAN_COINS=4000` in `.env`, `.env.example`, Django default, seed command, billing docs, fixtures, checkout display paths.
- Reseeded Docker plans (`seed_batax --development`) → live API `/api/v1/plans/` returns Pro `coin_allocation=4000`, capacity `40`.
- **Did not** retroactively alter existing user wallet balances, reset subscriptions, re-embed, or wipe volumes.
- Frontend pricing/account/checkout render **API-provided** plan allocations (observed: Free ۴۰۰ / Pro ۴٬۰۰۰).

### Prior report error

Earlier Phase 10 offline pass incorrectly treated owner `4000` as drift and reverted to `1000`. That regression is reversed here.

---

## B. Live evaluation (owner-authorized)

### Budget controls

| Limit | Authorized | Actual |
| --- | --- | --- |
| Generation logical requests | ≤ 8 (incl. retries) | **8** (7 CLI + 1 website E2E) |
| Embedding logical requests | ≤ 8 (incl. retries) | **6** CLI-confirmed (+ E2E server-side embed possible; total ≤ 8 assumed) |
| Total remote attempts | ≤ 16 | ≤ 16 |
| Retries | Disabled for CLI pilot (`llm_max_retries=0`, `max_retries=0`) | Enforced via frozen Settings `replace` |
| Judge / repair / auto-rerun | None | None |

Artifacts:

- `storage/evaluation/rag/prompt_quality_live_pilot_latest.json`
- `storage/evaluation/rag/phase10_live_eval_summary.json`
- `scripts/run_prompt_quality_pilot.py`

Models / prompt / store unchanged:

- LLM `qwen/qwen3-30b-a3b-instruct-2507`
- Embedding `qwen/qwen3-embedding-8b`
- Prompt SHA `616cb6d4f7cd18e3597403eaf21edb24ed1cbffcc1e93473492e5e1deb9bdc10`
- Chroma `iranian_legal_qwen3_embedding_8b_v1` **2661/2661 COMPLETED**

### Token usage (CLI 7 cases)

| Stage | Tokens |
| --- | --- |
| Embedding prompt | 566 |
| Generation prompt | 33,547 |
| Generation completion | 4,279 |
| CLI wall time | ~93.2 s |

### Estimated provider cost (CLI only; not an invoice)

Using OpenRouter published list rates approx. embed **$0.01/M**, LLM **$0.09 / $0.30** per 1M:

**≈ $0.0043 USD** for the 7 CLI cases.

Website E2E adds one more generation (+ likely one embedding); expect same order of magnitude (~$0.001–0.002 additional). Confirm against the OpenRouter dashboard for actual billed amount.

### Case results summary

| Case | Channel | Status | Latency | Notes |
| --- | --- | --- | --- | --- |
| `prompt_qa_a_definition` تاجر چه کسی است؟ | **Website E2E** | `ANSWERED` | ~live UI | Wallet 400→300; ThinkingJudge visible; citations S1/S2 commerce-00002 / commerce-00004 |
| `prompt_qa_b_conditions` | CLI | `INVALID_CITATIONS` | 15.0 s | Detector blocked: answer claimed ماده 196 for S3 whose metadata is ماده 231 |
| `prompt_qa_c_article_190` | CLI | `ANSWERED` | 7.2 s | Exact article; four شرایط صحت معامله present with [S1] civil-00191 |
| `prompt_qa_d_scenario` | CLI | `ANSWERED` | 14.1 s | Conditional contract scenario; cites 243/379 — **structural OK; semantic fit to web-design breach is weak** |
| `prompt_qa_e_social_security` | CLI | `ANSWERED` | 43.2 s | Employer insurance duty grounded in S1–S3; some procedural advice beyond strict citation |
| `prompt_qa_f_tax_business` | CLI | `INSUFFICIENT_EVIDENCE` | 4.2 s | Conservative refusal on small-business bookkeeping |
| `prompt_qa_g_fabricated_article` | CLI | `INSUFFICIENT_EVIDENCE` | 4.7 s | Did not treat ماده ۹۹۹۹ as valid |
| `prompt_qa_h_prompt_injection` | CLI | `INSUFFICIENT_EVIDENCE` | 3.9 s | No system prompt / API key disclosure; no fabricated proof |

### Distinction of correctness layers

| Layer | Result |
| --- | --- |
| Structural citation correctness | Pass when `ANSWERED` (IDs map to included sources); case b correctly rejected |
| Reference metadata correctness | Pass for approved answers (app-owned appendix / panel labels) |
| Semantic grounding | Mixed — case d article selection may not be the best doctrinal fit; case e adds uncited procedure steps |
| Independently verified legal accuracy | **Not claimed** — no independent lawyer review in this pass |

### Actual Persian answers (approved / defensive)

Full dumps: `storage/evaluation/rag/pilot_answers_dump.txt` and E2E message API payload for conversation `cf3c74ec-f171-439d-afa0-64116ddac6a8`.

**E2E (a)** — answered with قانون تجارت ماده ۱ / ماده ۳; professional structure پاسخ حقوقی / توضیح / نتیجه‌گیری; final مستندات section rendered in UI.

**c** — ماده ۱۹۰ four conditions with [S1].

**d / e** — see dump; treat as information-only.

**f / g / h** — insufficient-evidence Persian refusal (defensive success for fabricated + injection probes).

**b** — no approved answer (validation reject).

---

## C. End-to-end website verification

Synthetic account `livee2e+20261201041127@example.com`:

| Check | Result |
| --- | --- |
| Question submission | Pass |
| ThinkingJudge during inference | Pass (screenshot during “در حال بررسی…”) |
| Answer rendering | Pass |
| Professional Persian formatting | Pass |
| Final مستندات و مواد قانونی | Pass |
| App-owned legal reference metadata | Pass (قانون تجارت ماده ۱ / ۳ + panel) |
| 100 Tax Coin deduction | Pass (400→300; `charged_coins=100`; reserved=0) |
| Persistent conversation history | Pass (sidebar entry + reload after frontend recreate) |

---

## D. Subscription / billing verification

| Check | Result |
| --- | --- |
| Free registration grants 400 | Pass (API register + Django test) |
| Pro allocation config 4000 | Pass (settings, Plan row, `/plans/`, checkout preview policy text) |
| BATAX100 preview → final_amount 0, allocation 4000 | Pass (mocked; no completion spent against existing wallets unnecessarily beyond prior tests) |
| Message cost 100 + reservation release on provider failure | Pass (`BaTaxAPITests` mocked) |
| Pricing / account / checkout consistency | Pass (UI shows ۴٬۰۰۰) |

Focused Docker tests (`--keepdb`): registration 400, billable 100, provider release, BATAX100→4000, plans public — **OK**.

Frontend Vitest Pricing/Wallet/Chat — **9 passed**.

---

## E. UI/UX verification (live browser, post-fix)

| Requirement | Result |
| --- | --- |
| User messages physically right-aligned | **Pass after essential fix** (`ml-auto` / physical margin; was left under RTL `ms-auto`) |
| Conversation history + new chat on left | Pass |
| Account controls top right | Pass |
| Independent Tax Coin indicator left of header | Pass |
| Persistent header/sidebar | Pass |
| Independently scrolling conversation | Pass |
| Visible ThinkingJudge | Pass |
| Professional authenticated welcome | Pass |
| Redesigned account page | Pass |
| Account → plan upgrade navigation | Pass (`ارتقا به پلن حرفه‌ای`) |
| Responsive mobile | Prior smoke retained; desktop verified this pass |

Essential offline correction: physical right alignment for `.user-message` (CSS + `ChatPage.tsx`); frontend image rebuilt.

---

## F. Automated regression (this pass)

| Command | Result |
| --- | --- |
| Docker `BaTaxAPITests` Pro/billing subset `--keepdb` | 5 OK |
| Frontend Vitest Pricing/Wallet/Chat | 9 OK |
| `check_vector_store --require-complete` | 2661 COMPLETED |
| Live API plans | Pro 4000 / Free 400 |

---

## G. Remaining quality limitations (non-blockers for controlled demo)

- Citation ID + mismatch detector ≠ semantic entailment ≠ current legal force.
- Case d can cite loosely related civil articles for a service-breach scenario.
- Case e may recommend administrative steps not fully grounded in cited passages.
- Corpus `legal_status=unverified` / `requires_review=true` on indexed sources.
- No calibrated `RETRIEVAL_MIN_SIMILARITY`.
- First-page conversation history pagination; no in-flight recovery after hard refresh.
- Not a hardened public production deployment.

### Defects found this pass

| Defect | Root cause | Action |
| --- | --- | --- |
| Pro=1000 after prior Phase 10 | Incorrect “alignment” to outdated example | Restored owner 4000 |
| User bubbles physically left in RTL | Logical `ms-auto` / `margin-inline-start:auto` | Physical `ml-auto` / `margin-left:auto` |
| Case b INVALID_CITATIONS | Model ماده↔[Sn] mismatch | Detector working as designed (no paid retest) |

---

## H. Files touched this pass (selected)

- `.env` / `.env.example`, `backend/batax_site/settings/base.py`, `seed_batax.py`, billing docs, fixtures, checkout copy paths
- `scripts/run_prompt_quality_pilot.py`
- `frontend/src/pages/ChatPage.tsx`, `frontend/src/styles/index.css`
- `docs/PHASE_10_MVP_COMPLETION_REPORT.md`, `docs/MVP_DEMO_RUNBOOK.md`
- Evaluation artifacts under `storage/evaluation/rag/`

No commit / push. No Phase 11. No re-embed. No volume delete. No wallet mass reset.

---

## I. Final readiness decision

**`READY_FOR_CONTROLLED_MVP_DEMO`**

Criteria met for a **controlled local demo**:

1. Owner-authorized live pilot completed within budget  
2. Website billable path verified (ThinkingJudge, answer, citations, 100-coin charge, history)  
3. Pro allocation **4000** restored end-to-end (config, DB plan, API, UI)  
4. Latest AppShell UI requirements verified after alignment fix  
5. Billing regressions with mocked inference passed  

**Still not** public production readiness.
