"""Typed retrieval request/response contracts for framework-independent use."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


MODES = frozenset({'semantic', 'exact', 'auto'})
EVIDENCE_STATUSES = frozenset({
    'NO_RESULTS',
    'INSUFFICIENT_EVIDENCE',
    'AMBIGUOUS_REFERENCE',
    'UNASSESSED',
    'CANDIDATE_EVIDENCE_AVAILABLE',
})
MATCH_TYPES = frozenset({'exact', 'semantic', 'exact+semantic'})
FILTER_FIELDS = frozenset({
    'category', 'law_name', 'instrument_label', 'article_number', 'article_label',
    'legal_status', 'record_kind', 'requires_review', 'source_file',
})


@dataclass(frozen=True)
class RetrievalFilters:
    category: str | None = None
    law_name: str | None = None
    instrument_label: str | None = None
    article_number: str | None = None
    article_label: str | None = None
    legal_status: str | None = None
    record_kind: str | None = None
    requires_review: bool | None = None
    source_file: str | None = None

    def active_items(self) -> list[tuple[str, Any]]:
        items = []
        for name in FILTER_FIELDS:
            value = getattr(self, name)
            if value is not None:
                items.append((name, value))
        return items

    def to_chroma_where(self) -> dict | None:
        clauses = [{key: value} for key, value in self.active_items()]
        if not clauses:
            return None
        if len(clauses) == 1:
            return clauses[0]
        return {'$and': clauses}


@dataclass(frozen=True)
class LegalReference:
    original_reference: str
    article_number: str | None = None
    reference_kind: str | None = None  # ماده | اصل | تبصره
    law_name: str | None = None
    instrument_label: str | None = None
    category: str | None = None
    ambiguous: bool = False


@dataclass(frozen=True)
class SourceReference:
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


@dataclass
class RetrievedPassage:
    record_id: str
    text: str
    metadata: dict
    rank: int
    distance: float | None
    similarity: float | None
    match_type: str
    source_reference: SourceReference
    ranking_reason: str


@dataclass
class RetrievalRequest:
    query: str
    top_k: int | None = None
    candidate_k: int | None = None
    mode: str = 'auto'
    filters: RetrievalFilters | None = None
    allow_embeddings: bool = False
    min_similarity: float | None = None


@dataclass
class RetrievalResponse:
    original_query: str
    normalized_query: str
    mode: str
    effective_mode: str
    passages: list[RetrievedPassage]
    detected_references: list[LegalReference]
    evidence_status: str
    candidate_count: int
    returned_count: int
    warnings: list[str] = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    timings: dict = field(default_factory=dict)
    ambiguous_references: list[LegalReference] = field(default_factory=list)
    exact_lookup_status: str | None = None
    planned: bool = False

    def to_dict(self) -> dict:
        payload = asdict(self)
        return payload


@dataclass
class ContextBlock:
    source_id: str
    record_id: str
    text: str
    source_reference: SourceReference
    included: bool
    omission_reason: str | None = None


@dataclass
class BuiltContext:
    original_query: str
    blocks: list[ContextBlock]
    rendered_text: str
    included_count: int
    omitted_count: int
    character_count: int
    character_budget: int
    passage_budget: int
    warnings: list[str] = field(default_factory=list)
    evidence_status: str = 'UNASSESSED'

    def to_dict(self) -> dict:
        return asdict(self)


class RetrievalError(RuntimeError):
    """Sanitized retrieval failure."""


class RetrievalAuthorizationError(RetrievalError):
    """Semantic retrieval requires explicit live authorization."""
