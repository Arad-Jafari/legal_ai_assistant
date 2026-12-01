"""Offline/live retrieval metrics; provisional labels are not legal accuracy."""
from __future__ import annotations

import json
import statistics
from dataclasses import asdict, dataclass, field
from pathlib import Path
from time import perf_counter

from rag.dataset_loader import fingerprint
from rag.retrieval_types import RetrievalAuthorizationError, RetrievalError, RetrievalRequest, RetrievalFilters
from rag.retriever import LegalRetriever


@dataclass
class EvaluationCase:
    query_id: str
    query: str
    category: str | None
    expected_record_ids: list[str]
    expected_behavior: str
    query_type: str
    split: str
    label_status: str
    label_notes: str = ''
    mode: str = 'auto'
    filters: dict = field(default_factory=dict)


def load_evaluation_cases(path: Path) -> list[EvaluationCase]:
    rows = []
    for line_number, line in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            expected = raw.get('expected_record_ids') or []
            if not isinstance(expected, list) or any(not isinstance(item, str) for item in expected):
                raise ValueError('expected_record_ids must be a string list')
            rows.append(EvaluationCase(
                query_id=str(raw['query_id']),
                query=str(raw['query']),
                category=raw.get('category'),
                expected_record_ids=list(expected),
                expected_behavior=str(raw.get('expected_behavior', 'retrieve_relevant_evidence')),
                query_type=str(raw.get('query_type', 'semantic')),
                split=str(raw.get('split', 'dev')),
                label_status=str(raw.get('label_status', 'provisional')),
                label_notes=str(raw.get('label_notes', '')),
                mode=str(raw.get('mode', 'auto')),
                filters=dict(raw.get('filters') or {}),
            ))
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f'Invalid evaluation row at line {line_number}: {error}') from None
    if not rows:
        raise ValueError('Evaluation dataset is empty')
    return rows


def hit_rate_at_k(retrieved_ids: list[str], relevant_ids: list[str], k: int) -> float | None:
    if not relevant_ids:
        return None
    top = retrieved_ids[:k]
    return 1.0 if any(item in top for item in relevant_ids) else 0.0


def recall_at_k(retrieved_ids: list[str], relevant_ids: list[str], k: int) -> float | None:
    if not relevant_ids:
        return None
    top = set(retrieved_ids[:k])
    return len(top & set(relevant_ids)) / len(set(relevant_ids))


def precision_at_k(retrieved_ids: list[str], relevant_ids: list[str], k: int) -> float | None:
    """Precision over the first k returned ranks; if fewer than k results, denominator is len(returned)."""
    if not relevant_ids:
        return None
    top = retrieved_ids[:k]
    if not top:
        return 0.0
    return len(set(top) & set(relevant_ids)) / len(top)


def reciprocal_rank(retrieved_ids: list[str], relevant_ids: list[str]) -> float | None:
    if not relevant_ids:
        return None
    relevant = set(relevant_ids)
    for index, record_id in enumerate(retrieved_ids, start=1):
        if record_id in relevant:
            return 1.0 / index
    return 0.0


def mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def apply_threshold_filter(ranked: list[dict], threshold: float | None) -> list[dict]:
    if threshold is None:
        return list(ranked)
    return [row for row in ranked if row.get('similarity') is None or row['similarity'] >= threshold]


class RetrievalEvaluator:
    def __init__(self, settings, retriever: LegalRetriever):
        self.settings = settings
        self.retriever = retriever

    def evaluate_case(self, case: EvaluationCase, *, allow_embeddings: bool, top_k: int | None = None) -> dict:
        filters = None
        if case.filters:
            filters = RetrievalFilters(**{key: case.filters[key] for key in case.filters
                                          if key in RetrievalFilters.__dataclass_fields__})
        request = RetrievalRequest(
            query=case.query,
            top_k=top_k,
            mode=case.mode,
            filters=filters,
            allow_embeddings=allow_embeddings,
        )
        started = perf_counter()
        try:
            response = self.retriever.retrieve(request)
            error = None
        except RetrievalAuthorizationError as exc:
            return dict(
                query_id=case.query_id, status='authorization_required', error=str(exc),
                expected_behavior=case.expected_behavior, split=case.split,
            )
        except (RetrievalError, ValueError, OSError) as exc:
            return dict(
                query_id=case.query_id, status='failed', error=f'{type(exc).__name__}: {exc}',
                expected_behavior=case.expected_behavior, split=case.split,
                duration_seconds=perf_counter() - started,
            )
        duration = perf_counter() - started
        retrieved_ids = [passage.record_id for passage in response.passages]
        k = response.returned_count
        ranked = [
            dict(record_id=p.record_id, similarity=p.similarity, distance=p.distance, match_type=p.match_type)
            for p in response.passages
        ]
        metrics = {}
        if case.expected_behavior == 'retrieve_relevant_evidence' and case.expected_record_ids:
            metrics = dict(
                hit_rate_at_k=hit_rate_at_k(retrieved_ids, case.expected_record_ids, k or 1),
                recall_at_k=recall_at_k(retrieved_ids, case.expected_record_ids, k or 1),
                precision_at_k=precision_at_k(retrieved_ids, case.expected_record_ids, k or 1),
                mrr=reciprocal_rank(retrieved_ids, case.expected_record_ids),
            )
        behavior_ok = None
        if case.expected_behavior == 'ambiguous_reference':
            behavior_ok = response.evidence_status == 'AMBIGUOUS_REFERENCE' or response.exact_lookup_status == 'ambiguous'
        elif case.expected_behavior == 'no_results':
            behavior_ok = response.returned_count == 0 or response.evidence_status == 'NO_RESULTS'
        elif case.expected_behavior == 'exact_lookup':
            behavior_ok = any(pid in case.expected_record_ids for pid in retrieved_ids)
        return dict(
            query_id=case.query_id,
            status='ok',
            query=case.query,
            category=case.category,
            query_type=case.query_type,
            split=case.split,
            expected_behavior=case.expected_behavior,
            expected_record_ids=case.expected_record_ids,
            retrieved_record_ids=retrieved_ids,
            evidence_status=response.evidence_status,
            exact_lookup_status=response.exact_lookup_status,
            effective_mode=response.effective_mode,
            metrics=metrics,
            behavior_ok=behavior_ok,
            ranked_candidates=ranked,
            usage=response.usage,
            timings=response.timings,
            duration_seconds=duration,
            warnings=response.warnings,
            label_status=case.label_status,
        )

    def evaluate(self, cases: list[EvaluationCase], *, allow_embeddings: bool, limit: int | None = None,
                 split: str | None = None, thresholds: list[float] | None = None) -> dict:
        selected = [case for case in cases if split is None or case.split == split]
        if limit is not None:
            if type(limit) is not int or limit < 1:
                raise ValueError('limit must be a positive integer')
            selected = selected[:limit]
        if len(selected) > self.settings.retrieval_eval_max_queries:
            raise ValueError(
                f'Evaluation query budget exceeded: {len(selected)} > {self.settings.retrieval_eval_max_queries}'
            )
        if not allow_embeddings:
            return dict(
                status='PLANNED',
                queries=len(selected),
                query_ids=[case.query_id for case in selected],
                note='No embedding requests executed; pass --live to authorize paid query embeddings',
            )

        per_query = [self.evaluate_case(case, allow_embeddings=True) for case in selected]
        scored = [row for row in per_query if row.get('status') == 'ok' and row.get('metrics')]
        aggregate = {
            'hit_rate_at_k': mean([row['metrics']['hit_rate_at_k'] for row in scored
                                   if row['metrics'].get('hit_rate_at_k') is not None]),
            'recall_at_k': mean([row['metrics']['recall_at_k'] for row in scored
                                 if row['metrics'].get('recall_at_k') is not None]),
            'precision_at_k': mean([row['metrics']['precision_at_k'] for row in scored
                                    if row['metrics'].get('precision_at_k') is not None]),
            'mrr': mean([row['metrics']['mrr'] for row in scored if row['metrics'].get('mrr') is not None]),
        }
        by_category: dict[str, list[dict]] = {}
        for row in scored:
            by_category.setdefault(row.get('category') or 'unknown', []).append(row)
        category_metrics = {
            category: {
                'count': len(rows),
                'hit_rate_at_k': mean([r['metrics']['hit_rate_at_k'] for r in rows
                                       if r['metrics'].get('hit_rate_at_k') is not None]),
                'mrr': mean([r['metrics']['mrr'] for r in rows if r['metrics'].get('mrr') is not None]),
            }
            for category, rows in by_category.items()
        }
        behavior_rows = [row for row in per_query if row.get('behavior_ok') is not None]
        latencies = [row['duration_seconds'] for row in per_query if row.get('duration_seconds') is not None]
        api_requests = sum((row.get('usage') or {}).get('logical_api_requests') or 0
                           for row in per_query if row.get('status') == 'ok')
        threshold_sweep = None
        if thresholds:
            threshold_sweep = self.sweep_thresholds(per_query, thresholds)

        return dict(
            status='COMPLETED',
            queries_evaluated=len(per_query),
            failed=sum(1 for row in per_query if row.get('status') == 'failed'),
            aggregate_metrics=aggregate,
            category_metrics=category_metrics,
            exact_lookup_success_rate=mean([
                1.0 if row.get('behavior_ok') else 0.0
                for row in per_query
                if row.get('expected_behavior') == 'exact_lookup' and row.get('behavior_ok') is not None
            ]),
            ambiguous_handling_rate=mean([
                1.0 if row.get('behavior_ok') else 0.0
                for row in behavior_rows if row.get('expected_behavior') == 'ambiguous_reference'
            ]),
            empty_result_handling_rate=mean([
                1.0 if row.get('behavior_ok') else 0.0
                for row in behavior_rows if row.get('expected_behavior') == 'no_results'
            ]),
            latency_seconds=dict(average=mean(latencies), median=median(latencies)),
            logical_api_requests=api_requests,
            threshold_sweep=threshold_sweep,
            per_query=per_query,
            limitations=[
                'Labels are provisional engineering labels, not independent legal expert judgments.',
                'Unlabeled retrieved records are not treated as confirmed irrelevant.',
                'Similarity thresholds are experimental and not production confidence measures.',
            ],
        )

    def sweep_thresholds(self, per_query: list[dict], thresholds: list[float]) -> list[dict]:
        """Reuse ranked similarities; does not issue new embedding requests."""
        report = []
        labeled = [row for row in per_query
                   if row.get('status') == 'ok' and row.get('expected_record_ids')
                   and row.get('expected_behavior') == 'retrieve_relevant_evidence']
        for threshold in thresholds:
            hits, recalls, rejected = [], [], 0
            for row in labeled:
                filtered = apply_threshold_filter(row.get('ranked_candidates') or [], threshold)
                ids = [item['record_id'] for item in filtered]
                hit = hit_rate_at_k(ids, row['expected_record_ids'], max(1, len(ids)))
                recall = recall_at_k(ids, row['expected_record_ids'], max(1, len(ids)))
                if hit is not None:
                    hits.append(hit)
                if recall is not None:
                    recalls.append(recall)
                if not ids and row['expected_record_ids']:
                    rejected += 1
            report.append(dict(
                threshold=threshold,
                labeled_queries=len(labeled),
                mean_hit_rate=mean(hits),
                mean_recall=mean(recalls),
                false_rejection_count=rejected,
                note='Experimental sweep only; does not modify production configuration',
            ))
        return report


def write_evaluation_report(path: Path, report: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


def dataset_fingerprint(path: Path) -> str:
    return fingerprint(Path(path).read_text(encoding='utf-8'))
