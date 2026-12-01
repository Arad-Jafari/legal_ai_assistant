"""Unified request/response contracts for the framework-independent RAG pipeline."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from rag.retrieval_types import MODES, RetrievalFilters


ASSISTANT_STATUSES = frozenset({
    'ANSWERED',
    'PARTIAL_EVIDENCE',
    'INSUFFICIENT_EVIDENCE',
    'CLARIFICATION_REQUIRED',
    'AUTHORIZATION_REQUIRED',
    'INVALID_REQUEST',
    'CONFIGURATION_ERROR',
    'RETRIEVAL_ERROR',
    'CONTEXT_ERROR',
    'PROVIDER_ERROR',
    'INVALID_RESPONSE',
    'INVALID_CITATIONS',
    'INCOMPLETE_GENERATION',
    'UPSTREAM_FAILURE',
    'INTERNAL_ERROR',
})


@dataclass
class AssistantRequest:
    """Public pipeline request. Defaults keep paid inference disabled."""

    question: str
    mode: str = 'auto'
    top_k: int | None = None
    candidate_k: int | None = None
    filters: RetrievalFilters | None = None
    allow_live: bool = False
    include_diagnostics: bool = False

    def validated(self, *, query_max_chars: int, max_top_k: int) -> 'AssistantRequest':
        if not isinstance(self.question, str) or not self.question.strip():
            raise ValueError('Question must be nonempty text')
        if len(self.question) > query_max_chars:
            raise ValueError(f'Question exceeds RETRIEVAL_QUERY_MAX_CHARS ({query_max_chars})')
        if self.mode not in MODES:
            raise ValueError(f'Unsupported retrieval mode: {self.mode!r}')
        if self.top_k is not None:
            if type(self.top_k) is not int or self.top_k < 1:
                raise ValueError('top_k must be a positive integer')
            if self.top_k > max_top_k:
                raise ValueError(f'top_k cannot exceed {max_top_k}')
        if self.candidate_k is not None and (type(self.candidate_k) is not int or self.candidate_k < 1):
            raise ValueError('candidate_k must be a positive integer')
        if self.filters is not None and not isinstance(self.filters, RetrievalFilters):
            raise ValueError('filters must be RetrievalFilters or None')
        if type(self.allow_live) is not bool or type(self.include_diagnostics) is not bool:
            raise ValueError('allow_live and include_diagnostics must be booleans')
        return self


@dataclass
class StageUsage:
    logical_api_requests: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    usage_complete: bool = False
    requested_model: str | None = None
    returned_model: str | None = None
    finish_reason: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PipelineUsage:
    embedding: StageUsage | None = None
    generation: StageUsage | None = None
    total_logical_api_requests: int = 0
    available_embedding_tokens: int | None = None
    available_generation_input_tokens: int | None = None
    available_generation_output_tokens: int | None = None
    available_total_tokens: int | None = None
    usage_complete: bool = True

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PipelineTimings:
    request_validation_seconds: float | None = None
    retrieval_seconds: float | None = None
    context_construction_seconds: float | None = None
    generation_seconds: float | None = None
    total_pipeline_seconds: float | None = None
    nested: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PipelineError:
    stage: str
    code: str
    message: str
    retryable: bool | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class RetrievalSummary:
    mode: str
    effective_mode: str
    evidence_status: str
    returned_count: int
    candidate_count: int
    retrieved_record_ids: list[str] = field(default_factory=list)
    exact_lookup_status: str | None = None
    ambiguous_references: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class CitedSourceView:
    source_id: str
    record_id: str
    law_name: str | None = None
    instrument_label: str | None = None
    article_number: str | None = None
    article_label: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    source_file: str | None = None
    source_url: str | None = None
    source_version: str | None = None
    legal_status: str | None = None
    requires_review: bool | None = None
    review_flags: str | None = None
    citation_label: str | None = None
    category: str | None = None
    record_kind: str | None = None
    part: int | None = None
    parts: int | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AssistantResponse:
    request_id: str
    status: str
    question: str
    answer: str | None = None
    clarification_question: str | None = None
    sources: list[CitedSourceView] = field(default_factory=list)
    cited_source_ids: list[str] = field(default_factory=list)
    available_source_ids: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    retrieval_summary: RetrievalSummary | None = None
    usage: PipelineUsage = field(default_factory=PipelineUsage)
    timings: PipelineTimings = field(default_factory=PipelineTimings)
    error: PipelineError | None = None
    validation_errors: list[str] = field(default_factory=list)
    diagnostics: dict[str, Any] | None = None
    system_prompt_effective_sha256: str | None = None
    system_prompt_file_sha256: str | None = None

    def to_dict(self) -> dict:
        payload = asdict(self)
        return payload
