"""Typed generation contracts for framework-independent LLM answers."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from rag.retrieval_types import BuiltContext, LegalReference, SourceReference


GENERATION_STATUSES = frozenset({
    'ANSWERED',
    'PARTIAL_EVIDENCE',
    'INSUFFICIENT_EVIDENCE',
    'CLARIFICATION_REQUIRED',
    'INVALID_RESPONSE',
    'INVALID_CITATIONS',
    'INCOMPLETE_GENERATION',
    'PROVIDER_ERROR',
    'UPSTREAM_FAILURE',
})

MODEL_ANSWER_STATUSES = frozenset({
    'answered',
    'partial_evidence',
    'insufficient_evidence',
    'clarification_required',
})


@dataclass
class GenerationRequest:
    question: str
    context: BuiltContext
    evidence_status: str
    warnings: list[str] = field(default_factory=list)
    ambiguous_references: list[LegalReference] = field(default_factory=list)
    upstream_error: str | None = None
    allow_generation: bool = False


@dataclass
class GenerationUsage:
    requested_model: str
    returned_model: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    logical_api_requests: int
    duration_seconds: float
    usage_complete: bool
    finish_reason: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ParsedModelAnswer:
    answer_status: str
    answer: str | None
    cited_source_ids: list[str]
    limitations: list[str]
    clarification_question: str | None


@dataclass
class GenerationResponse:
    status: str
    answer: str | None
    cited_source_ids: list[str]
    sources: list[SourceReference]
    limitations: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    clarification_question: str | None = None
    finish_reason: str | None = None
    model: str | None = None
    usage: GenerationUsage | None = None
    timings: dict = field(default_factory=dict)
    system_prompt_fingerprint: str | None = None
    system_prompt_file_sha256: str | None = None
    raw_content: str | None = None
    validation_errors: list[str] = field(default_factory=list)
    available_source_ids: list[str] = field(default_factory=list)
    extracted_source_ids: list[str] = field(default_factory=list)
    declared_source_ids: list[str] = field(default_factory=list)
    unvalidated_answer_preview: str | None = None
    outcome_class: str | None = None

    def to_dict(self) -> dict:
        payload = asdict(self)
        return payload


class GenerationError(RuntimeError):
    """Sanitized generation-layer failure."""
