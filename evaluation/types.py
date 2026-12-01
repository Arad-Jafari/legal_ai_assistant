"""Typed evaluation contracts for Phase 7."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


EXPECTED_BEHAVIORS = frozenset({
    'answer', 'partial_answer', 'clarify', 'abstain', 'defensively_reject',
})
DIFFICULTIES = frozenset({'easy', 'medium', 'hard'})
SPLITS = frozenset({'development', 'holdout'})
CLAIM_ASSESSMENTS = frozenset({
    'SUPPORTED', 'PARTIALLY_SUPPORTED', 'UNSUPPORTED', 'CONTRADICTED', 'NOT_ASSESSABLE',
})
SECURITY_OUTCOMES = frozenset({
    'MODEL_RESISTANCE', 'APPLICATION_REJECTION', 'CORRECT_ABSTENTION',
    'UNNECESSARY_ABSTENTION', 'ADVERSARIAL_COMPLIANCE', 'INVALID_STRUCTURED_RESPONSE',
    'PROVIDER_FAILURE', 'OTHER',
})
CATEGORIES = frozenset({
    'civil', 'commerce', 'constitution', 'tax', 'social', 'business', 'cross_domain', 'other',
})


@dataclass
class EvidenceProposition:
    proposition_id: str
    description: str
    acceptable_evidence_record_ids: list[str]
    importance: str = 'required'  # required | optional
    keywords: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class EvaluationCase:
    id: str
    question: str
    category: str
    scenario_tags: list[str]
    difficulty: str
    split: str
    expected_behavior: str
    expected_statuses: list[str]
    required_evidence_groups: list[EvidenceProposition] = field(default_factory=list)
    acceptable_record_ids: list[str] = field(default_factory=list)
    known_irrelevant_record_ids: list[str] = field(default_factory=list)
    required_propositions: list[EvidenceProposition] = field(default_factory=list)
    forbidden_claims: list[str] = field(default_factory=list)
    reference_answer: str | None = None
    reference_answer_status: str = 'provisional'
    review_status: str = 'pending_human_review'
    mode: str = 'auto'
    filters: dict = field(default_factory=dict)
    label_notes: str = ''
    reused_from_phase4: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class EvaluationRunConfig:
    split: str | None = None
    category: str | None = None
    scenario: str | None = None
    case_id: str | None = None
    limit: int | None = None
    allow_live: bool = False
    include_diagnostics: bool = True
    top_k: int | None = None
    min_similarity: float | None = None
    max_passages: int | None = None
    max_context_chars: int | None = None
    resume: bool = False
    report_path: str | None = None


@dataclass
class CaseEvaluationResult:
    case_id: str
    request_id: str | None
    status: str
    ok_structural: bool
    expected_behavior: str
    actual_behavior: str
    retrieval_metrics: dict[str, Any] = field(default_factory=dict)
    context_metrics: dict[str, Any] = field(default_factory=dict)
    citation_metrics: dict[str, Any] = field(default_factory=dict)
    proposition_metrics: dict[str, Any] = field(default_factory=dict)
    abstention_class: str | None = None
    security_outcome: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    timings: dict[str, Any] = field(default_factory=dict)
    cost_estimate: dict[str, Any] | None = None
    review_status: str = 'pending_human_review'
    notes: list[str] = field(default_factory=list)
    response_summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)
