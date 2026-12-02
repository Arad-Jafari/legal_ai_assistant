# Persian evidence reliability correction

No local report matched production request 7901ccf9-181c-4c53-85e8-ca40a5801f1e.
Its candidate IDs/scores, context inclusion decisions and parsed limitations are
needed to attribute that exact failure. No paid reproduction was performed.

Read-only inspection of all 3856 source records found four containing مهریه,
two containing عندالمطالبه, and none containing عندالاستطاعه after script/mark
normalization and removal of spaces/ZWNJ for coverage counting. Term absence
does not prove semantic absence. The two عندالمطالبه hits concern civil Article
1110 and commercial Article 307, not the requested marriage-contract distinction.
Civil Article 1082 is civil-01085: its main مهر wording is OCR-damaged (هر), while
the monetary-mahr note remains present. Article 1085 also has damaged words.
The application must not reconstruct those provisions from general knowledge.
An authoritative source review/supplement is required before claiming complete
coverage of payment conditions and the requested distinction. Source files are
unchanged. No reconstructed text was stored or embedded.

Code inspection found no partial-to-insufficient mapping bug: partial_evidence
maps directly to PARTIAL_EVIDENCE. Since production reached generation, preflight
did not skip generation for that request. Without its parsed response, it cannot
be proved whether the model incorrectly abstained or lacked usable evidence.

Implemented corrections:

- Query normalization now handles Unicode compatibility presentation forms,
  Arabic vowel marks and tatweel in addition to existing Yeh/Kaf/digit handling.
  This also benefits exact legal-reference matching using the same normalizer.
  Stored passages and vectors are never normalized or rewritten by this change.
- The model payload again exposes instrument_label, article_number, part/parts
  and review_flags already available in application metadata. Removing instrument
  identity can obscure which instrument within a collection is being cited;
  removing part/OCR flags hides reliability limitations. Text remains exact.
- Prompts distinguish independently supported subanswers from unsupported parts
  of a comparison. They require PARTIAL_EVIDENCE only for genuinely supported
  readable evidence and require abstention when no material part is supported.
  They explicitly forbid inventing missing comparisons or reconstructing OCR.

No article-number injection, topic whitelist, forced ranking boost, threshold
change, extra API call, model switch, evidence truncation or citation repair was
introduced. DeepSeek remains available and the active production selection is
unchanged; Qwen rollback support remains. No reasoning controls were verified or
added. The generic Qwen default remains unchanged because production selects its
model through environment/Compose.

Offline tests verify script equivalence, exact evidence/metadata preservation,
partial/insufficient status handling with mocked responses and no provider calls
when context is empty. Existing regressions cover multi-source/unknown citations
and truncation. These tests are not live legal-quality benchmarks. They cannot
guarantee natural model behavior on a future request.

User-supplied measurements (different requests; not a controlled A/B): Qwen
provider latency 33.44 s with 2384 input/4041 output tokens; latest DeepSeek
16.04 s with 2446 input/1658 output tokens, 20.41 s pipeline total. The latter
is an abstention, not a successful substantive answer. No post-patch performance
measurement exists. Restoring source metadata can slightly increase prompt size;
it prioritizes grounding over token reduction. No paid requests are necessary to
apply query normalization, and empty-context generation remains skipped.

Published rates https://aigap.app/platform-v2/pricing give Qwen $0.10 input/$0.90
output and DeepSeek $0.15 input/$0.60 output per million tokens. Assuming uncached
input, all completion tokens billed at output rate and no retries, these examples
estimate $0.0038753 and $0.0013617 respectively. They exclude embeddings, currency
conversion and fees, and are not actual charges. Cost per successful legal answer
cannot be estimated from these samples: there is no measured quality-approved
success rate. Compare identical frozen evidence with expert grading after owner
spending authorization; do not count unsupported forced answers as successes.

Deployment must preserve .env and knowledge volumes. Rebuild only the API service
after publishing the reviewed source. Roll back by restoring the previous source
revision and rebuilding the API image; no database or embedding rollback is needed.
