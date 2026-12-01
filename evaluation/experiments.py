"""Isolated retrieval/context experiment helpers with candidate-pool reuse."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from rag.retrieval_evaluator import apply_threshold_filter


@dataclass
class CandidatePool:
    case_id: str
    question: str
    ranked: list[dict]
    embedding_usage: dict
    effective_mode: str
    evidence_status: str


def truncate_top_k(ranked: list[dict], top_k: int) -> list[dict]:
    if type(top_k) is not int or top_k < 1:
        raise ValueError('top_k must be a positive integer')
    return list(ranked[:top_k])


def apply_experiment(pool: CandidatePool, *, top_k: int, threshold: float | None) -> dict[str, Any]:
    filtered = apply_threshold_filter(deepcopy(pool.ranked), threshold)
    selected = truncate_top_k(filtered, top_k)
    return dict(
        case_id=pool.case_id,
        top_k=top_k,
        min_similarity=threshold,
        retrieved_record_ids=[row['record_id'] for row in selected],
        candidate_pool_size=len(pool.ranked),
        after_threshold=len(filtered),
        returned_count=len(selected),
        embedding_reused=True,
        fresh_embedding=False,
        effective_mode=pool.effective_mode,
        evidence_status=pool.evidence_status,
    )


BASELINE_CONFIG = dict(
    candidate_k=20,
    top_k=5,
    min_similarity=None,
    max_context_chars=16000,
    max_passages=5,
    temperature=0.2,
    max_output_tokens=1500,
)

PROPOSED_TOP_K = (1, 3, 5, 10)
PROPOSED_THRESHOLDS = (None, 0.40, 0.50, 0.60, 0.65, 0.70)
PROPOSED_CONTEXT_CHARS = (6000, 10000, 16000)
PROPOSED_PASSAGES = (1, 3, 5)
