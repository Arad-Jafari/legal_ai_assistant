"""Claim-level faithfulness review framework (human-reviewed by default)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from evaluation.types import CLAIM_ASSESSMENTS


@dataclass
class ClaimReview:
    claim_id: str
    claim_text: str
    cited_source_ids: list[str] = field(default_factory=list)
    assessment: str = 'NOT_ASSESSABLE'
    supporting_record_ids: list[str] = field(default_factory=list)
    reason: str | None = None
    review_method: str = 'pending_human_review'

    def validated(self) -> 'ClaimReview':
        if self.assessment not in CLAIM_ASSESSMENTS:
            raise ValueError(f'Invalid claim assessment: {self.assessment}')
        return self

    def to_dict(self) -> dict:
        return asdict(self.validated())


def empty_claim_scaffold(answer: str | None) -> list[dict]:
    """Produce a pending human-review scaffold; does not assert entailment."""
    if not answer:
        return []
    return [ClaimReview(
        claim_id='C1',
        claim_text=answer[:500],
        assessment='NOT_ASSESSABLE',
        reason='Automated semantic entailment is not implemented; human review required.',
        review_method='pending_human_review',
    ).to_dict()]
