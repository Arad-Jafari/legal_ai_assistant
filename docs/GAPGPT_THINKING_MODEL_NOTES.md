# GapGPT thinking-model notes (qwen3.6-35b-a3b)

## Observed production behavior

`qwen3.6-35b-a3b` often emits `reasoning` / `reasoning_content` before final `message.content`.
Completion token budgets are shared with reasoning. With large RAG prompts, the model can hit
`finish_reason=length` before the JSON answer is complete (`INCOMPLETE_GENERATION`).

## GapGPT-documented controls

Public GapGPT quickstart/docs emphasize OpenAI-compatible `/v1/chat/completions` and model IDs.
They do **not** clearly document a stable GapGPT-supported request field that disables thinking
for `qwen3.6-35b-a3b`.

Upstream Qwen documentation describes `extra_body.enable_thinking` / `thinking_budget` for some
Qwen3.6 deployments. A prior TaxYar probe against GapGPT with `enable_thinking=false` still
returned reasoning content. Therefore TaxYar does **not** send undocumented GapGPT reasoning
controls in the production path.

## Mitigations implemented without changing the model

- Shorter system prompt focused on citation exactness and concise JSON output.
- Compact user JSON payload (no pretty-print; trimmed source metadata).
- Existing `LLM_MAX_OUTPUT_TOKENS=4096` retained (not blindly increased).

## Alternative models (not switched)

If GapGPT catalog still lists non-thinking Qwen chat routes (for example `gapgpt-qwen-3.6`),
evaluate them in a controlled experiment before any production model change:

| Candidate | Notes |
| --- | --- |
| `qwen3.6-35b-a3b` (current) | Thinking/hybrid; strongest reasoning, higher truncation risk |
| `gapgpt-qwen-3.6` | Often marketed as a standard chat route; may reduce reasoning overhead |

Do not change `LLM_MODEL` in production without an approved A/B quality check on Persian legal
citation accuracy.

## Verification limits and current changes (2026-12-02)

The probe and candidate-model statements above were already present in the working
tree; they have not been independently reproduced in this task. A search restricted
to GapGPT documentation did not establish support for disabling reasoning. Treat
all alternative model availability/non-thinking claims as unverified. No reasoning
parameters, model switch, or live requests were introduced.

Current additions record provider-reported reasoning token counts when available,
whether a reasoning field was present (never its contents), exact input character
count, and configured output budget in LLMClient.usage. Characters are not token
estimates; prompt_tokens remains the provider's actual count when available.
No budget increase was made. Empty reasoning-exhausted responses remain provider
failures, and every nonempty length-finished response remains incomplete even if
the JSON happens to parse. The existing timeout, SDK retries and JSON-object
transport behavior are unchanged (including the existing 400/422 fallback).

Citation equality is still exact set equality after harmless case/digit/bracket
formatting normalization. Inline surrounding whitespace is now recognized, while
S01 does not alias S1 and malformed full-width S markers cannot hide beside a valid
citation. Missing, unused, omitted and unknown IDs still fail. No citations are
added, dropped, or inferred to repair answers. A compact one-source output example
avoids encouraging unused S2 citations or a duplicated model-written source list.

The generator sends only system and current-question/evidence messages, with no
conversation history input. This avoids history overhead but does not solve
follow-up resolution; conversational context must not be assumed present. No
evidence text or retrieval settings were shortened or changed in this task.

Regressions are mocked fixtures, not a live Mehrieh/CEO/VAT benchmark or proof of
reduced reasoning cost. Historical mismatch cannot be attributed precisely to
formatting versus omitted/extra IDs without the original raw response. Thinking
budget exhaustion is supported by the reported length-finished completion, but
the reasoning token fraction is unknown unless the provider reports it.
