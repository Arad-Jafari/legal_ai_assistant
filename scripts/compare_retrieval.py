"""Retrieval configuration comparison CLI with candidate-pool reuse."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ai.orchestrator import LegalAssistant
from config import load_settings
from evaluation.dataset import filter_cases, load_rag_evaluation_cases
from evaluation.experiments import (
    BASELINE_CONFIG, PROPOSED_THRESHOLDS, PROPOSED_TOP_K, CandidatePool, apply_experiment,
)
from evaluation.metrics import retrieval_metrics_for_case
from rag.manifest import utc_now
from rag.retrieval_types import RetrievalFilters, RetrievalRequest


def _configure_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass


def _parse_thresholds(raw: str | None) -> list[float | None]:
    if not raw:
        return list(PROPOSED_THRESHOLDS)
    values = []
    for part in raw.split(','):
        part = part.strip().lower()
        if part in {'unset', 'none', ''}:
            values.append(None)
        else:
            values.append(float(part))
    return values


def _parse_topk(raw: str | None) -> list[int]:
    if not raw:
        return list(PROPOSED_TOP_K)
    return [int(part.strip()) for part in raw.split(',') if part.strip()]


def main(argv=None) -> int:
    _configure_stdout()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--split', choices=['development', 'holdout'], default='development')
    parser.add_argument('--limit', type=int)
    parser.add_argument('--thresholds')
    parser.add_argument('--top-k-values')
    parser.add_argument('--candidate-pool-k', type=int, default=20)
    args = parser.parse_args(argv)
    settings = load_settings()
    cases = filter_cases(
        load_rag_evaluation_cases(settings.rag_eval_path),
        split=args.split,
        limit=args.limit,
    )
    thresholds = _parse_thresholds(args.thresholds)
    top_ks = _parse_topk(args.top_k_values)

    if not args.live:
        report = dict(
            execution_status='PLANNED',
            evaluation_status='PENDING_LIVE',
            split=args.split,
            cases_planned=[case.id for case in cases],
            thresholds=thresholds,
            top_k_values=top_ks,
            baseline_configuration=BASELINE_CONFIG,
            candidate_reuse='one embedding + large candidate pool per question, then offline filter/top-k',
            note='No paid retrieval experiment requests executed; pass --live to authorize',
            max_embedding_requests=settings.rag_experiment_max_embedding_requests,
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    if len(cases) > settings.rag_experiment_max_embedding_requests:
        print('FAIL: case count exceeds RAG_EXPERIMENT_MAX_EMBEDDING_REQUESTS')
        return 1

    assistant = None
    try:
        assistant = LegalAssistant.create(settings)
        pools: list[CandidatePool] = []
        for case in cases:
            filters = None
            if case.filters:
                filters = RetrievalFilters(**{
                    key: case.filters[key] for key in case.filters
                    if key in RetrievalFilters.__dataclass_fields__
                })
            response = assistant.retriever.retrieve(RetrievalRequest(
                query=case.question,
                top_k=args.candidate_pool_k,
                candidate_k=max(args.candidate_pool_k, settings.retrieval_candidate_k),
                mode=case.mode if case.mode != 'exact' else 'auto',
                filters=filters,
                allow_embeddings=True,
            ))
            ranked = [
                dict(record_id=p.record_id, similarity=p.similarity, distance=p.distance, match_type=p.match_type)
                for p in response.passages
            ]
            pools.append(CandidatePool(
                case_id=case.id, question=case.question, ranked=ranked,
                embedding_usage=dict(response.usage), effective_mode=response.effective_mode,
                evidence_status=response.evidence_status,
            ))

        comparisons = []
        for pool, case in zip(pools, cases):
            row = dict(case_id=case.id, experiments=[])
            for threshold in thresholds:
                for top_k in top_ks:
                    applied = apply_experiment(pool, top_k=top_k, threshold=threshold)
                    metrics = retrieval_metrics_for_case(case, applied['retrieved_record_ids'])
                    row['experiments'].append(dict(**applied, retrieval_metrics=metrics))
            comparisons.append(row)

        report = dict(
            execution_status='COMPLETED',
            evaluation_status='COMPLETED',
            generated_at=utc_now(),
            split=args.split,
            cases_executed=len(cases),
            embedding_requests=len(cases),
            thresholds=thresholds,
            top_k_values=top_ks,
            baseline_configuration=BASELINE_CONFIG,
            application_defaults_unchanged=True,
            comparisons=comparisons,
            note='Candidate pools reused offline across threshold/top-k combinations',
        )
        out = settings.rag_eval_experiment_path / f"compare_{utc_now().replace(':', '').replace('+', 'p')}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        (settings.rag_eval_experiment_path / 'latest_compare.json').write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8',
        )
        print(json.dumps({k: report[k] for k in report if k != 'comparisons'}, ensure_ascii=False, indent=2))
        print(f'Wrote {out}')
        return 0
    except KeyboardInterrupt:
        print('Interrupted by user. In-flight embeddings may still incur charges.', file=sys.stderr)
        return 130
    except Exception as error:  # noqa: BLE001
        print(f'FAIL: {type(error).__name__}: {error}')
        return 1
    finally:
        if assistant is not None:
            assistant.close()


if __name__ == '__main__':
    raise SystemExit(main())
