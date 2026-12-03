"""Owner-authorized, dollar-bounded presentation evaluation; no production writes."""
from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import asdict, replace
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
from time import perf_counter

import httpx

from ai.api_client import APIClient
from ai.generator import LegalGenerator
from ai.llm_client import GENERATION_MAX_RETRIES, LLMClient, models_match
from ai.orchestrator import LegalAssistant
from ai.pipeline_types import AssistantRequest
from config import ROOT, load_settings
from rag.dataset_loader import load_dataset
from rag.context_builder import ContextBuilder
from rag.embedder import Embedder
from rag.manifest import build_manifest
from rag.retriever import LegalRetriever
from rag.retrieval_types import RetrievalRequest
from rag.vector_store import VectorStore

MODEL = 'gapgpt-deepseek-v4.1-flash'
PRICING_URL = 'https://gapgpt.ir/api/v1/pricing'
LEDGER_PATH = ROOT / 'storage/evaluation/presentation_live_budget.json'
RESULT_PATH = ROOT / 'storage/evaluation/presentation_live_results.json'


class BudgetExceeded(RuntimeError):
    pass


class SpendingLedger:
    """Reserve every physical attempt before sending, including failed attempts.

    Input bound: complete UTF-8 request bytes plus 8192 framing/special-token
    allowance. Byte-fallback tokenization cannot exceed one token per byte.
    Output bound: requested max_tokens (including reasoning). Unknown usage and
    failed requests retain their full reservation; cache discounts are ignored.
    This is a conservative rate-card bound, not a provider billing receipt.
    """

    def __init__(self, path: Path, rates: dict, cap: str = '0.10', *, resume: bool = False):
        if path.exists() and not resume:
            raise ValueError('Existing spending ledger: refusing an accidental second paid run')
        self.path, self.rates, self.cap = path, rates, Decimal(cap)
        self.attempts: list[dict] = []
        self.blocked = False
        self.current_case_id = None
        if resume:
            prior = json.loads(path.read_text(encoding='utf-8'))
            if Decimal(prior['cap_usd']) != self.cap or self.cap != Decimal('0.10'):
                raise ValueError('Resume cannot change the original cumulative authorization')
            self.attempts = prior['attempts']
            self.blocked = prior['blocked']
            if self.accounted > self.cap:
                raise ValueError('Existing ledger exceeds authorization')
        self.save()

    @property
    def accounted(self) -> Decimal:
        return sum((Decimal(row['accounted_usd']) for row in self.attempts), Decimal(0))

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps(dict(
            cap_usd=str(self.cap), accounted_usd=str(self.accounted),
            pricing_source=PRICING_URL, rates=self.rates,
            blocked=self.blocked, attempts=self.attempts,
        ), indent=2), encoding='utf-8')
        temporary.replace(self.path)

    def reserve(self, request: httpx.Request):
        body = json.loads(request.content)
        embedding = request.url.path.endswith('/embeddings')
        expected = 'gemini-embedding-001' if embedding else MODEL
        if (request.url.host not in {'api.gapgpt.ir', 'api.gapapi.com'}
                or request.url.scheme != 'https'
                or (not embedding and not request.url.path.endswith('/chat/completions'))
                or body.get('model') != expected):
            raise BudgetExceeded('Unexpected evaluation endpoint or model')
        input_bound = len(request.content) + 8192
        output_bound = 0 if embedding else body.get('max_tokens')
        if type(output_bound) is not int or not 0 <= output_bound <= 4096:
            raise BudgetExceeded('Missing or unsupported output bound')
        rates = self.rates[expected]
        amount = (Decimal(input_bound) * Decimal(str(rates['input']))
                  + Decimal(output_bound) * Decimal(str(rates['output']))) / 1_000_000
        if self.blocked or self.accounted + amount > self.cap:
            self.blocked = True
            self.save()
            raise BudgetExceeded('Authorized dollar budget cannot cover the next attempt')
        row = dict(model=expected, kind='embedding' if embedding else 'generation',
                   case_id=self.current_case_id,
                   input_bound=input_bound, output_bound=output_bound,
                   reserved_usd=str(amount), accounted_usd=str(amount),
                   usage=None, http_status=None)
        self.attempts.append(row)
        request.extensions['presentation_attempt'] = len(self.attempts) - 1
        self.save()  # Durable before dispatch: an interrupted attempt remains charged.

    def settle(self, response: httpx.Response):
        row = self.attempts[response.request.extensions['presentation_attempt']]
        row['http_status'] = response.status_code
        if response.is_success:
            response.read()
            try:
                usage = response.json().get('usage', {})
                inp = usage.get('prompt_tokens')
                out = usage.get('completion_tokens')
                total = usage.get('total_tokens')
                if row['kind'] == 'embedding' and type(total) is int:
                    inp = max(inp or 0, total)
                    out = 0
                if type(inp) is int and type(out) is int and inp >= 0 and out >= 0:
                    if inp > row['input_bound'] or out > row['output_bound']:
                        self.blocked = True
                        self.save()
                        raise BudgetExceeded('Provider usage exceeds the reserved token bound')
                    rate = self.rates[row['model']]
                    row['accounted_usd'] = str((Decimal(inp) * Decimal(str(rate['input']))
                                                + Decimal(out) * Decimal(str(rate['output']))) / 1_000_000)
                    row['usage'] = dict(prompt_tokens=inp, completion_tokens=out,
                                        total_tokens=total)
            except (ValueError, TypeError, AttributeError):
                pass  # Unknown usage retains the maximum reservation.
        self.save()


class BoundedAPI(APIClient):
    def __init__(self, settings, ledger, **kwargs):
        super().__init__(settings, **kwargs)
        self.ledger = ledger

    def _count_request(self, request):
        self.ledger.reserve(request)
        super()._count_request(request)

    def _response_headers(self, response):
        super()._response_headers(response)
        self.ledger.settle(response)


class ObservedRetriever(LegalRetriever):
    last_response = None

    def retrieve(self, request):
        self.last_response = None
        response = super().retrieve(request)
        self.last_response = response
        return response


class ObservedLLM(LLMClient):
    last_content = None

    def complete(self, messages):
        self.last_content = None
        completion = super().complete(messages)
        self.last_content = completion.content  # Final content only; never reasoning.
        return completion


def get_rates() -> dict:
    response = httpx.get(PRICING_URL, timeout=20)
    response.raise_for_status()
    rows = {r['model_name']: r for r in response.json()['data']}
    rates = {}
    for model in (MODEL, 'gemini-embedding-001'):
        row = rows[model]
        if row['pricing_type'] != 'token':
            raise ValueError('Unsupported rate-card units')
        rates[model] = dict(input=row['input_token_price'], output=row['output_token_price'])
        if any(Decimal(str(v)) <= 0 for v in rates[model].values()):
            raise ValueError('Missing or invalid model prices')
    return rates


def tree_hashes(path: Path) -> dict:
    return {str(p.relative_to(path)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in path.rglob('*') if p.is_file()}


def snapshot_store(source: Path, destination: Path):
    """Open source SQLite in read-only mode; let Chroma touch only the copy."""
    destination.mkdir()
    for entry in source.iterdir():
        if entry.is_dir():
            shutil.copytree(entry, destination / entry.name)
        elif not entry.name.startswith('chroma.sqlite3'):
            shutil.copy2(entry, destination / entry.name)
    with closing(sqlite3.connect((source / 'chroma.sqlite3').as_uri() + '?mode=ro', uri=True)) as original:
        with closing(sqlite3.connect(destination / 'chroma.sqlite3')) as copy:
            original.backup(copy)


def model_identity_failed(entries: list[dict]) -> bool:
    """Stop further spending on a reproducible transport compatibility blocker."""
    return any(entry.get('returned_model') is not None
               and not models_match(MODEL, entry['returned_model']) for entry in entries)


def completed_case_ids(rows: list[dict], *, retrieval_only: bool) -> set[str]:
    return {row['id'] for row in rows if (
        bool(row.get('retrieval_executed') or row.get('retrieved_passages'))
        if retrieval_only else bool(row.get('benchmark_executed'))
    )}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--resume', action='store_true', help='Preserve prior charges/reservations; execute unfinished evaluations only')
    parser.add_argument('--retrieval-only', action='store_true', help='Complete source checks without generation when the generation provider is blocked')
    parser.add_argument('--case-file', type=Path, default=ROOT / 'evaluation/presentation_questions.json')
    parser.add_argument('--system-prompt', type=Path, help='Evaluation-only frozen prompt; never modifies production settings')
    args = parser.parse_args(argv)
    if not args.live:
        print('PLAN: 38 exact owner cases; DeepSeek + Gemini; $0.10 cap; isolated Chroma snapshot. No network.')
        return 0
    settings = replace(load_settings(), llm_model=MODEL)
    if args.system_prompt:
        settings = replace(settings, llm_system_prompt_path=args.system_prompt.resolve())
    spec = json.loads(args.case_file.read_text(encoding='utf-8'))
    cases = [*spec['questions'], *spec.get('scenarios', [])]
    dataset = load_dataset(settings.data_path, 3856)
    before = tree_hashes(settings.chroma_path)
    rates = get_rates()
    prior = json.loads(RESULT_PATH.read_text(encoding='utf-8')) if args.resume else None
    if prior and prior['dataset_sha256'] != dataset.checksum:
        raise ValueError('Cannot resume with a different dataset')
    ledger = SpendingLedger(LEDGER_PATH, rates, resume=args.resume)
    payload = dict(model=MODEL, embedding=settings.embedding_model, dimensions=settings.dimensions,
                   output_budget=settings.llm_max_output_tokens, retries=settings.max_retries,
                   llm_retries=GENERATION_MAX_RETRIES, dataset_sha256=dataset.checksum,
                   case_file=str(args.case_file),
                   cases=[], pricing_source=PRICING_URL, rates=rates,
                   source_chroma_before_sha256=before,
                   source_chroma_unchanged=None, dataset_unchanged=None)
    if prior:
        payload['cases'] = prior['cases']
        payload['prior_run_metadata'] = {k: v for k, v in prior.items() if k != 'cases'}
        payload['resumed_from_accounted_usd'] = str(ledger.accounted)
    completed_ids = completed_case_ids(payload['cases'], retrieval_only=args.retrieval_only)
    payload['execution_mode'] = 'retrieval_only' if args.retrieval_only else 'full_pipeline'
    RESULT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    with tempfile.TemporaryDirectory(prefix='taxyar-presentation-', ignore_cleanup_errors=True) as folder:
        copy_path = Path(folder) / 'chroma'
        snapshot_store(settings.chroma_path, copy_path)
        isolated = replace(settings, chroma_path=copy_path)
        store = VectorStore(isolated, build_manifest(isolated, dataset)).initialize(create=False)
        if store.count() != 3856:
            raise ValueError('Expected exactly 3856 existing knowledge-base records')
        embed_api = BoundedAPI(isolated, ledger)
        chat_api = BoundedAPI(isolated, ledger, timeout=isolated.llm_timeout,
                              max_retries=GENERATION_MAX_RETRIES)
        embedder = Embedder(isolated, api=embed_api)
        retriever = ObservedRetriever(isolated, store, embedder)
        llm = ObservedLLM(isolated, chat_api)
        assistant = LegalAssistant(isolated, retriever=retriever,
                                   generator=LegalGenerator(isolated, llm), store=store)
        try:
            for case in cases:
                if case['id'] in completed_ids:
                    continue
                if ledger.blocked:
                    break
                ledger.current_case_id = case['id']
                start = perf_counter()
                llm.last_content = None
                emb_start, gen_start = len(embedder.usage), len(llm.usage)
                try:
                    if args.retrieval_only:
                        retrieval = retriever.retrieve(RetrievalRequest(
                            query=case['question'], mode=isolated.pipeline_default_mode, allow_embeddings=True))
                        context = ContextBuilder(isolated).build(retrieval)
                        row = dict(case, response=None, generation_content=None, classification='REVIEW',
                                   generation_not_executed_reason='Repeated provider timeouts; cumulative budget preserved',
                                   retrieval_evidence_status=retrieval.evidence_status,
                                   retrieval_timings=retrieval.timings,
                                   context_sources=[dict(source_id=b.source_id, record_id=b.record_id,
                                                        included=b.included) for b in context.blocks])
                    else:
                        response = assistant.ask(AssistantRequest(
                            question=case['question'], allow_live=True, include_diagnostics=True))
                        classification = ('REVIEW' if response.status in {
                            'ANSWERED', 'PARTIAL_EVIDENCE', 'INSUFFICIENT_EVIDENCE', 'CLARIFICATION_REQUIRED'
                        } else 'FAIL')
                        row = dict(case, response=response.to_dict(),
                                   generation_content=llm.last_content, classification=classification)
                except Exception as error:
                    row = dict(case, execution_error=type(error).__name__, classification='FAIL')
                retrieved = retriever.last_response
                row['retrieved_passages'] = [] if retrieved is None else [
                    dict(record_id=p.record_id, text=p.text, source=asdict(p.source_reference),
                         rank=p.rank, similarity=p.similarity, match_type=p.match_type)
                    for p in retrieved.passages]
                row.update(seconds=perf_counter() - start,
                           benchmark_executed=not args.retrieval_only,
                           retrieval_executed=retrieved is not None,
                           embedding_usage=embedder.usage[emb_start:], generation_usage=llm.usage[gen_start:])
                payload['cases'].append(row)
                payload['accounted_usd'] = str(ledger.accounted)
                RESULT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
                print(f"{case['id']}: {(row.get('response') or {}).get('status', row.get('execution_error', 'RETRIEVAL_ONLY'))}; "
                      f"seconds={row['seconds']:.3f}; accounted_usd={ledger.accounted}", flush=True)
                if model_identity_failed(row['generation_usage']):
                    payload['stop_reason'] = 'BLOCKING_MODEL_IDENTITY_MISMATCH'
                    break
        finally:
            embed_api.close()
            chat_api.close()
            payload['source_chroma_unchanged'] = tree_hashes(settings.chroma_path) == before
            payload['dataset_unchanged'] = hashlib.sha256(settings.data_path.read_bytes()).hexdigest() == dataset.checksum
            payload['accounted_usd'] = str(ledger.accounted)
            payload['budget_stopped'] = ledger.blocked
            executed_ids = {row['id'] for row in payload['cases'] if row.get('benchmark_executed')}
            payload['unexecuted_ids'] = [c['id'] for c in cases if c['id'] not in executed_ids]
            retrieved_ids = completed_case_ids(payload['cases'], retrieval_only=True)
            payload['retrieval_unexecuted_ids'] = [c['id'] for c in cases if c['id'] not in retrieved_ids]
            RESULT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        # Chroma may keep Windows handles until process exit; retain only this
        # temporary copy when needed, never remove or mutate the source store.
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
