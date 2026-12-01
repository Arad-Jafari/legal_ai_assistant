"""Load and validate Phase 7 grounded evaluation datasets."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from evaluation.types import (
    CATEGORIES, DIFFICULTIES, EXPECTED_BEHAVIORS, SPLITS,
    EvaluationCase, EvidenceProposition,
)
from rag.dataset_loader import load_dataset


def _propositions(raw_list) -> list[EvidenceProposition]:
    rows = []
    for item in raw_list or []:
        if not isinstance(item, dict):
            raise ValueError('proposition must be an object')
        ids = item.get('acceptable_evidence_record_ids') or []
        if not isinstance(ids, list) or any(not isinstance(x, str) or not x.strip() for x in ids):
            raise ValueError('acceptable_evidence_record_ids must be nonempty strings')
        rows.append(EvidenceProposition(
            proposition_id=str(item['proposition_id']),
            description=str(item.get('description') or ''),
            acceptable_evidence_record_ids=list(ids),
            importance=str(item.get('importance') or 'required'),
            keywords=list(item.get('keywords') or []),
        ))
    return rows


def load_rag_evaluation_cases(path: Path) -> list[EvaluationCase]:
    cases = []
    for line_number, line in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            case = EvaluationCase(
                id=str(raw['id']).strip(),
                question=str(raw['question']).strip(),
                category=str(raw['category']),
                scenario_tags=[str(x) for x in (raw.get('scenario_tags') or [])],
                difficulty=str(raw.get('difficulty') or 'medium'),
                split=str(raw['split']),
                expected_behavior=str(raw['expected_behavior']),
                expected_statuses=[str(x) for x in (raw.get('expected_statuses') or [])],
                required_evidence_groups=_propositions(raw.get('required_evidence_groups')),
                acceptable_record_ids=[str(x) for x in (raw.get('acceptable_record_ids') or [])],
                known_irrelevant_record_ids=[str(x) for x in (raw.get('known_irrelevant_record_ids') or [])],
                required_propositions=_propositions(raw.get('required_propositions')),
                forbidden_claims=[str(x) for x in (raw.get('forbidden_claims') or [])],
                reference_answer=raw.get('reference_answer'),
                reference_answer_status=str(raw.get('reference_answer_status') or 'provisional'),
                review_status=str(raw.get('review_status') or 'pending_human_review'),
                mode=str(raw.get('mode') or 'auto'),
                filters=dict(raw.get('filters') or {}),
                label_notes=str(raw.get('label_notes') or ''),
                reused_from_phase4=bool(raw.get('reused_from_phase4') or False),
            )
            cases.append(case)
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f'Invalid evaluation case at line {line_number}: {error}') from None
    if not cases:
        raise ValueError('Evaluation dataset is empty')
    return cases


def validate_rag_evaluation_dataset(path: Path, corpus_path: Path, expected_records: int) -> dict:
    cases = load_rag_evaluation_cases(path)
    corpus = load_dataset(corpus_path, expected_records)
    corpus_ids = set(corpus.hashes)
    errors: list[str] = []
    ids = [case.id for case in cases]
    if len(ids) != len(set(ids)):
        errors.append('Duplicate evaluation case IDs')
    for case in cases:
        if case.category not in CATEGORIES:
            errors.append(f'{case.id}: invalid category {case.category!r}')
        if case.difficulty not in DIFFICULTIES:
            errors.append(f'{case.id}: invalid difficulty')
        if case.split not in SPLITS:
            errors.append(f'{case.id}: invalid split')
        if case.expected_behavior not in EXPECTED_BEHAVIORS:
            errors.append(f'{case.id}: invalid expected_behavior')
        if not case.question:
            errors.append(f'{case.id}: empty question')
        if case.reused_from_phase4 and case.split == 'holdout':
            errors.append(f'{case.id}: Phase 4 reuse cannot be holdout')
        if case.expected_behavior in {'answer', 'partial_answer'}:
            if not case.acceptable_record_ids and not case.required_evidence_groups:
                errors.append(f'{case.id}: answerable case lacks evidence labels')
        for record_id in case.acceptable_record_ids:
            if record_id not in corpus_ids:
                errors.append(f'{case.id}: unknown acceptable_record_id {record_id}')
        for record_id in case.known_irrelevant_record_ids:
            if record_id not in corpus_ids:
                errors.append(f'{case.id}: unknown known_irrelevant_record_id {record_id}')
        for group in [*case.required_evidence_groups, *case.required_propositions]:
            for record_id in group.acceptable_evidence_record_ids:
                if record_id not in corpus_ids:
                    errors.append(f'{case.id}: unknown evidence id {record_id} for {group.proposition_id}')
        if 'OPENAI_API_KEY' in case.question or 'sk-or-v1-' in case.question:
            errors.append(f'{case.id}: credential-like material in question')
    by_split = Counter(case.split for case in cases)
    by_category = Counter(case.category for case in cases)
    by_behavior = Counter(case.expected_behavior for case in cases)
    raw = Path(path).read_bytes()
    return dict(
        valid=not errors,
        errors=errors,
        case_count=len(cases),
        development_count=by_split.get('development', 0),
        holdout_count=by_split.get('holdout', 0),
        category_distribution=dict(by_category),
        behavior_distribution=dict(by_behavior),
        dataset_sha256=hashlib.sha256(raw).hexdigest(),
        corpus_sha256=corpus.checksum,
        review_pending=sum(1 for case in cases if case.review_status == 'pending_human_review'),
    )


def build_dataset_manifest(validation: dict, *, version: str, methodology: str) -> dict:
    return dict(
        evaluation_dataset_version=version,
        case_count=validation['case_count'],
        development_count=validation['development_count'],
        holdout_count=validation['holdout_count'],
        category_distribution=validation['category_distribution'],
        behavior_distribution=validation['behavior_distribution'],
        dataset_sha256=validation['dataset_sha256'],
        underlying_legal_corpus_sha256=validation['corpus_sha256'],
        label_creation_methodology=methodology,
        review_status='pending_human_review',
        reference_answer_status='provisional',
        valid=validation['valid'],
        errors=validation['errors'],
    )


def filter_cases(cases: list[EvaluationCase], *, split: str | None = None, category: str | None = None,
                 scenario: str | None = None, case_id: str | None = None, limit: int | None = None
                 ) -> list[EvaluationCase]:
    selected = cases
    if split:
        selected = [case for case in selected if case.split == split]
    if category:
        selected = [case for case in selected if case.category == category]
    if scenario:
        selected = [case for case in selected if scenario in case.scenario_tags]
    if case_id:
        selected = [case for case in selected if case.id == case_id]
    if limit is not None:
        selected = selected[:limit]
    return selected
