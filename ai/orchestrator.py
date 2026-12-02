"""Framework-independent RAG orchestrator coordinating retrieval, context, and generation.

Construction performs no network I/O and does not ingest documents. Paid embedding and
LLM calls require AssistantRequest.allow_live=True (or ask(..., allow_live=True)).

Concurrency: existing embedder/LLM usage lists and Chroma clients are not verified as
thread-safe. Treat LegalAssistant as single-request-at-a-time per instance.
"""
from __future__ import annotations

from ai.latency import traced, timed, request_id as latency_request_id

import logging
import uuid
from time import perf_counter
from typing import Any

from ai.api_client import ProviderError
from ai.generation_types import GenerationError, GenerationRequest, GenerationResponse
from ai.generator import LegalGenerator
from ai.llm_client import LLMClient
from ai.pipeline_types import (
    ASSISTANT_STATUSES,
    AssistantRequest,
    AssistantResponse,
    CitedSourceView,
    PipelineError,
    PipelineTimings,
    PipelineUsage,
    RetrievalSummary,
    StageUsage,
)
from config import Settings, load_settings
from rag.context_builder import ContextBuilder
from rag.dataset_loader import load_dataset
from rag.embedder import Embedder
from rag.manifest import build_manifest
from rag.retrieval_types import (
    BuiltContext,
    RetrievalAuthorizationError,
    RetrievalError,
    RetrievalFilters,
    RetrievalRequest,
    RetrievalResponse,
)
from rag.retriever import LegalRetriever
from rag.vector_store import StoreError, VectorStore

logger = logging.getLogger(__name__)


class ConfigurationError(RuntimeError):
    """Missing or incompatible local dependencies for the assistant."""


def _source_view(source_id: str, src) -> CitedSourceView:
    return CitedSourceView(
        source_id=source_id,
        record_id=src.record_id,
        law_name=src.law_name,
        instrument_label=src.instrument_label,
        article_number=src.article_number,
        article_label=src.article_label,
        page_start=src.page_start,
        page_end=src.page_end,
        source_file=src.source_file,
        source_url=src.source_url,
        source_version=src.source_version,
        legal_status=src.legal_status,
        requires_review=src.requires_review,
        review_flags=src.review_flags,
        citation_label=src.citation_label,
        category=src.category,
        record_kind=src.record_kind,
        part=src.part,
        parts=src.parts,
    )


def _embedding_usage(retrieval: RetrievalResponse | None, *, configured_embedding_model: str | None = None
                     ) -> StageUsage | None:
    if retrieval is None:
        return None
    usage = retrieval.usage or {}
    requested = usage.get('requested_model') or configured_embedding_model
    returned = usage.get('returned_model')  # only from provider response; never fabricated
    return StageUsage(
        logical_api_requests=int(usage.get('logical_api_requests') or 0),
        prompt_tokens=usage.get('available_prompt_tokens'),
        total_tokens=usage.get('available_total_tokens'),
        usage_complete=bool(usage.get('usage_complete')),
        requested_model=requested,
        returned_model=returned,
    )


def _generation_usage(generation: GenerationResponse | None) -> StageUsage | None:
    if generation is None or generation.usage is None:
        return None
    usage = generation.usage
    return StageUsage(
        logical_api_requests=usage.logical_api_requests,
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        total_tokens=usage.total_tokens,
        usage_complete=usage.usage_complete,
        requested_model=usage.requested_model,
        returned_model=usage.returned_model,
        finish_reason=usage.finish_reason,
    )


def consolidate_user_warnings(warnings: list[str], *, cited_record_ids: list[str] | None = None) -> list[str]:
    """Deduplicate repetitive verification chatter for user-facing output.

    Keeps one canonical legal disclaimer and source-specific flags for cited records.
    Detailed candidate diagnostics remain available via include_diagnostics.
    """
    canonical = (
        'هشدار: اعتبار، کامل بودن و آخرین اصلاحات منابع حقوقی باید با مراجع رسمی بررسی شود.'
    )
    cited = set(cited_record_ids or [])
    out: list[str] = []
    saw_legal = False
    for item in warnings:
        if 'مراجع رسمی' in item or 'اعتبار، کامل بودن' in item:
            if not saw_legal:
                out.append(canonical)
                saw_legal = True
            continue
        if 'legal_status=' in item or 'requires_review=' in item:
            record_id = item.split(' ', 1)[0]
            if cited and record_id not in cited and not item.startswith('S'):
                # Keep cited-source specific flags; drop uncited candidate noise when cited set known.
                if not any(record_id == cid for cid in cited):
                    continue
            if item not in out:
                out.append(item)
            continue
        if item not in out:
            out.append(item)
    if not saw_legal and any('unverified' in w or 'requires_review' in w or 'مراجع رسمی' in w for w in warnings):
        out.insert(0, canonical)
    return out


def _aggregate_usage(retrieval: RetrievalResponse | None,
                     generation: GenerationResponse | None,
                     *, configured_embedding_model: str | None = None) -> PipelineUsage:
    embedding = _embedding_usage(retrieval, configured_embedding_model=configured_embedding_model)
    gen = _generation_usage(generation)
    emb_requests = 0 if embedding is None else embedding.logical_api_requests
    gen_requests = 0 if gen is None else gen.logical_api_requests
    emb_tokens = None if embedding is None else embedding.total_tokens
    gen_in = None if gen is None else gen.prompt_tokens
    gen_out = None if gen is None else gen.completion_tokens
    gen_total = None if gen is None else gen.total_tokens
    totals = [value for value in (emb_tokens, gen_total) if value is not None]
    available_total = sum(totals) if totals else None
    usage_complete = True
    if emb_requests and (embedding is None or not embedding.usage_complete):
        usage_complete = False
    if gen_requests and (gen is None or not gen.usage_complete):
        usage_complete = False
    if emb_requests == 0 and gen_requests == 0:
        usage_complete = True
    return PipelineUsage(
        embedding=embedding,
        generation=gen,
        total_logical_api_requests=emb_requests + gen_requests,
        available_embedding_tokens=emb_tokens,
        available_generation_input_tokens=gen_in,
        available_generation_output_tokens=gen_out,
        available_total_tokens=available_total,
        usage_complete=usage_complete,
    )


def _retrieval_summary(retrieval: RetrievalResponse) -> RetrievalSummary:
    return RetrievalSummary(
        mode=retrieval.mode,
        effective_mode=retrieval.effective_mode,
        evidence_status=retrieval.evidence_status,
        returned_count=retrieval.returned_count,
        candidate_count=retrieval.candidate_count,
        retrieved_record_ids=[passage.record_id for passage in retrieval.passages],
        exact_lookup_status=retrieval.exact_lookup_status,
        ambiguous_references=[
            dict(
                original_reference=ref.original_reference,
                article_number=ref.article_number,
                law_name=ref.law_name,
                ambiguous=ref.ambiguous,
            )
            for ref in retrieval.ambiguous_references
        ],
        warnings=list(retrieval.warnings),
    )


def _cited_from_generation(generation: GenerationResponse, context: BuiltContext) -> list[CitedSourceView]:
    included = {block.source_id: block for block in context.blocks if block.included}
    views = []
    for source_id in generation.cited_source_ids:
        block = included.get(source_id)
        if block is not None:
            views.append(_source_view(source_id, block.source_reference))
            continue
        # Fall back to generator sources by order if mapping lost (should not happen).
        for src in generation.sources:
            if src.record_id and all(view.record_id != src.record_id for view in views):
                views.append(_source_view(source_id, src))
                break
    return views


class LegalAssistant:
    """Reusable RAG service for CLI and future Django integration.

    Startup (when using create()/default construction):
    - Loads settings (no network).
    - Opens existing Chroma collection (local I/O only; may write Chroma maintenance data).
    - Builds ExactReferenceIndex lazily on first retrieval that needs it.

    Lazy / first-use:
    - Embedder and LLM client construct the shared OpenRouter SDK client on first paid call.
    - Exact reference index is built from store metadata on first ensure_index().

    Reused across requests on one instance:
    - Settings, VectorStore, Embedder, Retriever, ContextBuilder, LegalGenerator, API transport.

    Injected dependencies: pass retriever / context_builder / generator for offline tests.
    Call close() to release transport resources when finished.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        retriever: LegalRetriever | None = None,
        context_builder: ContextBuilder | None = None,
        generator: LegalGenerator | None = None,
        store: VectorStore | None = None,
        embedder: Embedder | None = None,
        open_store: bool = True,
    ):
        self.settings = settings if settings is not None else load_settings()
        self._store = store
        self._embedder = embedder
        self._retriever = retriever
        self._context_builder = context_builder
        self._generator = generator
        self._owns_embedder = embedder is None and retriever is None
        self._owns_generator = generator is None
        self._opened = False
        if open_store and retriever is None and store is None:
            self._ensure_store()
        elif store is not None or retriever is not None:
            self._opened = True

    @classmethod
    def create(cls, settings: Settings | None = None) -> 'LegalAssistant':
        """Construct an assistant bound to the configured persistent collection."""
        return cls(settings=settings, open_store=True)

    @timed('knowledge_base_initialization')
    def _ensure_store(self) -> VectorStore:
        if self._store is not None:
            return self._store
        try:
            dataset = load_dataset(self.settings.data_path, self.settings.ingest_expected_records)
            manifest = build_manifest(self.settings, dataset)
            self._store = VectorStore(self.settings, manifest).initialize(create=False)
            self._opened = True
            return self._store
        except (StoreError, ValueError, OSError) as error:
            raise ConfigurationError(str(error)) from error

    def _ensure_embedder(self) -> Embedder:
        if self._embedder is None:
            self._embedder = Embedder(self.settings)
            self._owns_embedder = True
        return self._embedder

    @property
    def retriever(self) -> LegalRetriever:
        if self._retriever is None:
            store = self._ensure_store()
            self._retriever = LegalRetriever(self.settings, store, self._ensure_embedder())
        return self._retriever

    @property
    def context_builder(self) -> ContextBuilder:
        if self._context_builder is None:
            self._context_builder = ContextBuilder(self.settings)
        return self._context_builder

    @property
    def generator(self) -> LegalGenerator:
        if self._generator is None:
            self._generator = LegalGenerator(self.settings, LLMClient(self.settings))
            self._owns_generator = True
        return self._generator

    def knowledge_base_count(self) -> int | None:
        try:
            return self._ensure_store().count()
        except ConfigurationError:
            return None

    def _usage(self, retrieval, generation) -> PipelineUsage:
        return _aggregate_usage(
            retrieval, generation, configured_embedding_model=self.settings.embedding_model,
        )

    @traced('pipeline')
    def ask(self, question: str | AssistantRequest, **kwargs: Any) -> AssistantResponse:
        """Answer one independent legal question. No conversational memory is retained."""
        request_id = latency_request_id()
        started = perf_counter()
        timings = PipelineTimings()
        retrieval: RetrievalResponse | None = None
        context: BuiltContext | None = None
        generation: GenerationResponse | None = None
        question_text = ''

        try:
            validate_started = perf_counter()
            request = self._coerce_request(question, kwargs)
            request = request.validated(
                query_max_chars=self.settings.retrieval_query_max_chars,
                max_top_k=self.settings.retrieval_max_top_k,
            )
            question_text = request.question.strip()
            timings.request_validation_seconds = perf_counter() - validate_started
        except ValueError as error:
            timings.total_pipeline_seconds = perf_counter() - started
            return self._response(
                request_id=request_id,
                status='INVALID_REQUEST',
                question=str(getattr(question, 'question', question) or ''),
                timings=timings,
                error=PipelineError('validation', 'INVALID_REQUEST', str(error), False),
                validation_errors=[str(error)],
            )

        logger.info(
            'pipeline_start request_id=%s mode=%s allow_live=%s',
            request_id, request.mode, request.allow_live,
        )

        try:
            retrieval_started = perf_counter()
            retrieval = self.retriever.retrieve(RetrievalRequest(
                query=question_text,
                top_k=request.top_k,
                candidate_k=request.candidate_k,
                mode=request.mode,
                filters=request.filters,
                allow_embeddings=bool(request.allow_live),
            ))
            timings.retrieval_seconds = perf_counter() - retrieval_started
            timings.nested['retrieval'] = dict(retrieval.timings)
        except RetrievalAuthorizationError as error:
            timings.retrieval_seconds = perf_counter() - started - (timings.request_validation_seconds or 0)
            timings.total_pipeline_seconds = perf_counter() - started
            return self._response(
                request_id=request_id,
                status='AUTHORIZATION_REQUIRED',
                question=question_text,
                timings=timings,
                usage=self._usage(None, None),
                error=PipelineError('retrieval', 'AUTHORIZATION_REQUIRED', str(error), False),
                limitations=['Paid embedding/generation requires allow_live=True or --live'],
                warnings=['No paid API requests were executed'],
            )
        except ProviderError as error:
            timings.total_pipeline_seconds = perf_counter() - started
            return self._response(
                request_id=request_id,
                status='PROVIDER_ERROR',
                question=question_text,
                timings=timings,
                usage=self._usage(retrieval, None),
                retrieval_summary=None if retrieval is None else _retrieval_summary(retrieval),
                error=PipelineError('retrieval', 'PROVIDER_ERROR', str(error), True),
            )
        except (RetrievalError, StoreError) as error:
            timings.total_pipeline_seconds = perf_counter() - started
            return self._response(
                request_id=request_id,
                status='RETRIEVAL_ERROR',
                question=question_text,
                timings=timings,
                usage=self._usage(retrieval, None),
                error=PipelineError('retrieval', 'RETRIEVAL_ERROR', str(error), False),
            )
        except ConfigurationError as error:
            timings.total_pipeline_seconds = perf_counter() - started
            return self._response(
                request_id=request_id,
                status='CONFIGURATION_ERROR',
                question=question_text,
                timings=timings,
                error=PipelineError('configuration', 'CONFIGURATION_ERROR', str(error), False),
            )

        try:
            context_started = perf_counter()
            context = self.context_builder.build(retrieval)
            timings.context_construction_seconds = perf_counter() - context_started
        except ValueError as error:
            timings.total_pipeline_seconds = perf_counter() - started
            return self._response(
                request_id=request_id,
                status='CONTEXT_ERROR',
                question=question_text,
                timings=timings,
                usage=self._usage(retrieval, None),
                retrieval_summary=_retrieval_summary(retrieval),
                error=PipelineError('context', 'CONTEXT_ERROR', str(error), False),
            )

        generation_request = GenerationRequest(
            question=question_text,
            context=context,
            evidence_status=retrieval.evidence_status,
            warnings=list(dict.fromkeys([*retrieval.warnings, *context.warnings])),
            ambiguous_references=list(retrieval.ambiguous_references),
            allow_generation=bool(request.allow_live),
        )

        try:
            generation_started = perf_counter()
            generation = self.generator.generate(generation_request)
            timings.generation_seconds = perf_counter() - generation_started
            timings.nested['generation'] = dict(generation.timings)
        except GenerationError as error:
            # Candidate evidence available but live generation not authorized.
            timings.total_pipeline_seconds = perf_counter() - started
            message = str(error)
            status = 'AUTHORIZATION_REQUIRED' if 'authorization' in message.lower() else 'UPSTREAM_FAILURE'
            return self._response(
                request_id=request_id,
                status=status,
                question=question_text,
                timings=timings,
                usage=self._usage(retrieval, None),
                retrieval_summary=_retrieval_summary(retrieval),
                available_source_ids=[block.source_id for block in context.blocks if block.included],
                warnings=consolidate_user_warnings(list(generation_request.warnings)),
                limitations=[message],
                error=PipelineError('generation', status, message, False),
                diagnostics=self._diagnostics(request, retrieval, context, None),
            )
        except ProviderError as error:
            timings.total_pipeline_seconds = perf_counter() - started
            return self._response(
                request_id=request_id,
                status='PROVIDER_ERROR',
                question=question_text,
                timings=timings,
                usage=self._usage(retrieval, generation),
                retrieval_summary=_retrieval_summary(retrieval),
                error=PipelineError('generation', 'PROVIDER_ERROR', str(error), True),
                diagnostics=self._diagnostics(request, retrieval, context, generation),
            )
        except Exception as error:  # noqa: BLE001 - convert unexpected failures to controlled response
            timings.total_pipeline_seconds = perf_counter() - started
            logger.exception('pipeline_internal_error request_id=%s', request_id)
            return self._response(
                request_id=request_id,
                status='INTERNAL_ERROR',
                question=question_text,
                timings=timings,
                usage=self._usage(retrieval, generation),
                retrieval_summary=_retrieval_summary(retrieval),
                error=PipelineError('pipeline', 'INTERNAL_ERROR', 'Unexpected pipeline failure', False),
            )

        timings.total_pipeline_seconds = perf_counter() - started
        status = generation.status if generation.status in ASSISTANT_STATUSES else 'INTERNAL_ERROR'
        sources = _cited_from_generation(generation, context)
        cited_records = [src.record_id for src in sources]
        diagnostics = self._diagnostics(request, retrieval, context, generation) or {}
        diagnostics['raw_warning_count'] = len(generation.warnings)
        diagnostics['candidate_warnings'] = [
            item for item in generation.warnings
            if ('legal_status=' in item or 'requires_review=' in item)
            and item.split(' ', 1)[0] not in set(cited_records)
        ]
        response = self._response(
            request_id=request_id,
            status=status,
            question=question_text,
            answer=generation.answer,
            clarification_question=generation.clarification_question,
            sources=sources,
            cited_source_ids=list(generation.cited_source_ids),
            available_source_ids=list(generation.available_source_ids),
            limitations=list(generation.limitations),
            warnings=consolidate_user_warnings(
                list(dict.fromkeys(generation.warnings)), cited_record_ids=cited_records,
            ),
            retrieval_summary=_retrieval_summary(retrieval),
            usage=self._usage(retrieval, generation),
            timings=timings,
            validation_errors=list(generation.validation_errors),
            system_prompt_effective_sha256=generation.system_prompt_fingerprint,
            system_prompt_file_sha256=generation.system_prompt_file_sha256,
            diagnostics=diagnostics if request.include_diagnostics else None,
        )
        logger.info(
            'pipeline_done request_id=%s status=%s logical_requests=%s duration=%.3f',
            request_id, response.status, response.usage.total_logical_api_requests,
            timings.total_pipeline_seconds or 0.0,
        )
        return response

    def _coerce_request(self, question: str | AssistantRequest, kwargs: dict) -> AssistantRequest:
        if isinstance(question, AssistantRequest):
            if kwargs:
                raise ValueError('Pass either AssistantRequest or keyword overrides, not both')
            return question
        filters = kwargs.pop('filters', None)
        if filters is None:
            active = {}
            for key in ('category', 'law_name', 'instrument_label', 'article_number', 'article_label',
                        'legal_status', 'record_kind', 'source_file'):
                if key in kwargs and kwargs[key] is not None:
                    active[key] = kwargs.pop(key)
            if 'requires_review' in kwargs and kwargs['requires_review'] is not None:
                active['requires_review'] = kwargs.pop('requires_review')
            if active:
                filters = RetrievalFilters(**active)
        request = AssistantRequest(
            question=question,
            mode=kwargs.pop('mode', getattr(self.settings, 'pipeline_default_mode', 'auto')),
            top_k=kwargs.pop('top_k', None),
            candidate_k=kwargs.pop('candidate_k', None),
            filters=filters,
            allow_live=kwargs.pop('allow_live', False),
            include_diagnostics=kwargs.pop('include_diagnostics', False),
        )
        if kwargs:
            raise ValueError(f'Unsupported ask() parameters: {sorted(kwargs)}')
        return request

    def _diagnostics(self, request: AssistantRequest, retrieval: RetrievalResponse | None,
                     context: BuiltContext | None, generation: GenerationResponse | None) -> dict | None:
        if not request.include_diagnostics:
            return None
        payload: dict[str, Any] = {
            'retrieval_evidence_status': None if retrieval is None else retrieval.evidence_status,
            'context_included_count': None if context is None else context.included_count,
            'context_omitted_count': None if context is None else context.omitted_count,
            'context_included_source_ids': (
                [] if context is None else [block.source_id for block in context.blocks if block.included]
            ),
            'context_omitted': (
                [] if context is None else [
                    dict(source_id=block.source_id, record_id=block.record_id, reason=block.omission_reason)
                    for block in context.blocks if not block.included
                ]
            ),
        }
        if generation is not None:
            payload['generation_status'] = generation.status
            payload['extracted_source_ids'] = list(generation.extracted_source_ids)
            payload['declared_source_ids'] = list(generation.declared_source_ids)
            payload['unvalidated_answer_preview'] = generation.unvalidated_answer_preview
            payload['outcome_class'] = generation.outcome_class
        return payload

    def _response(self, *, request_id: str, status: str, question: str, timings: PipelineTimings,
                  usage: PipelineUsage | None = None, answer: str | None = None,
                  clarification_question: str | None = None, sources: list | None = None,
                  cited_source_ids: list | None = None, available_source_ids: list | None = None,
                  limitations: list | None = None, warnings: list | None = None,
                  retrieval_summary: RetrievalSummary | None = None, error: PipelineError | None = None,
                  validation_errors: list | None = None, diagnostics: dict | None = None,
                  system_prompt_effective_sha256: str | None = None,
                  system_prompt_file_sha256: str | None = None) -> AssistantResponse:
        return AssistantResponse(
            request_id=request_id,
            status=status,
            question=question,
            answer=answer,
            clarification_question=clarification_question,
            sources=list(sources or []),
            cited_source_ids=list(cited_source_ids or []),
            available_source_ids=list(available_source_ids or []),
            limitations=list(limitations or []),
            warnings=list(warnings or []),
            retrieval_summary=retrieval_summary,
            usage=usage if usage is not None else PipelineUsage(),
            timings=timings,
            error=error,
            validation_errors=list(validation_errors or []),
            diagnostics=diagnostics,
            system_prompt_effective_sha256=system_prompt_effective_sha256,
            system_prompt_file_sha256=system_prompt_file_sha256,
        )

    def close(self) -> None:
        if self._owns_generator and self._generator is not None:
            self._generator.close()
        if self._owns_embedder and self._embedder is not None:
            api = getattr(self._embedder, 'api', None)
            if api is not None and hasattr(api, 'close'):
                api.close()
