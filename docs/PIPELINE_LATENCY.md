# Pipeline latency tracing

INFO logs from `ai.latency` use `latency ` followed by a JSON object. The existing
production root console logging emits them without environment/config changes.
No prompts, questions, documents, credentials, response bodies, or reasoning text
are serialized. Only application-owned stage labels, UUIDs, numeric metrics and
completion/failure flags are emitted. `success` means the span returned without
throwing; consult `pipeline_done` for the business result (e.g. PARTIAL_EVIDENCE).

The original 46.763-second summary is insufficient to reconstruct past stage
durations. HTTP 200 says nothing about latency. Two logical requests do not prove
two HTTP attempts. No live requests were executed to reproduce that trace.

## Reading the next production request

1. Find `pipeline_done request_id=...`. Filter all `latency` events for that UUID.
2. Read the `summary` event. `pipeline` is the AI pipeline boundary;
   `backend_rag_total` additionally includes lock wait and cold initialization.
   Their elapsed times intentionally differ. Request/DB/wallet work outside this
   backend adapter, proxy/network time and frontend rendering are outside both.
3. Sort span `exclusive_seconds` to locate time without double-counting. Parent
   `duration_seconds` includes children: **never sum all inclusive durations**.
   `parent_span_id`, `span_id` and `offset_seconds` describe the sequential tree.
   Uninstrumented work is included in its parent's exclusive time. The root span
   includes response construction; the older pipeline response timing may end
   slightly earlier. Logging overhead is also included in parent exclusive time.
4. Compare `embedding_provider_request`, `chromadb_query`, `exact_lookup`,
   `exact_index_initialization`, `retrieval_merge_filter_order`,
   `context_construction`, `system_prompt_loading`, `prompt_construction`,
   `chat_provider_request`, `json_parsing`, `citation_validation`, and
   `article_attribution_validation`. Skipped stages are absent, not measured zero.
   There is no separate learned/API reranker: merge/filter/order is local work.
5. Provider spans surround the entire synchronous SDK operation, including lazy
   client creation, retries, backoff, full body reading and SDK deserialization.
   Count `http_attempt_started` metrics under that provider span. Response metrics
   give status and time through response headers, **not full-body duration**.
   Connection failures may have a start without a response event. Additional
   starts may represent SDK retries, redirects or the existing 400/422 JSON-format
   fallback. Attempt offsets show gaps; gaps include body handling and SDK work
   as well as backoff, so do not label them exact sleep durations. Injected test
   clients without these hooks do not report actual HTTP attempts.
6. Metrics expose prompt characters, a clearly approximate `ceil(chars/4)` token
   estimate, actual provider prompt/completion/reasoning/total tokens when present,
   reasoning presence, message count and included-source count. The estimate is
   not a Qwen tokenizer and can be inaccurate for Persian. Null means unavailable.
   Provider latency cannot distinguish remote queueing from model reasoning or
   final-answer generation without further provider telemetry.

The backend serializes requests with its existing lock. `backend_lock_wait`
measures acquisition; `backend_assistant_initialization` measures cached lookup
or first-use construction. Cold loading includes dataset/manifest/Chroma open via
`knowledge_base_initialization`. Exact-index construction is lazy. Request IDs
are isolated using ContextVar, reset even on exceptions, and reused by the nested
orchestrator. These trace IDs match pipeline response IDs; separate backend HTTP
or billing request identifiers are not substituted or changed.

## Checks and deployment

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
cd backend
..\.venv\Scripts\python.exe -c "import os,runpy,sys; os.environ['DATABASE_HOST']=''; sys.argv=['manage.py','test','tests','apps','-v','1']; runpy.run_path('manage.py',run_name='__main__')"
```

After owner review/commit/push, on the VPS:

```bash
cd /var/www/taxyar
git pull --ff-only origin main
docker compose -p taxyar -f docker-compose.yml --env-file .env up -d --build
curl -fsS http://127.0.0.1:3100/api/health/live/
curl -fsS http://127.0.0.1:3100/api/health/ready/
docker compose -p taxyar -f docker-compose.yml logs --since=15m taxyar-api | grep 'REQUEST_UUID'
```

No model, dimensionality, retrieval limits, citation policy, generation budget,
timeout, retry counts, production secrets, database contents, or response schema
are changed. Timing decorators on query/validation code preserve its original
arguments, return values, and exceptions. No new retry loop is introduced.
