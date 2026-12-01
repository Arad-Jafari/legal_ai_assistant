"""Evaluation report serialization and baseline comparison."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from evaluation.metrics import mean_ignore_none, summarize_latencies
from rag.manifest import utc_now


def write_json_report(path: Path, report: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    # Round-trip check for UTF-8 Persian preservation
    loaded = json.loads(path.read_text(encoding='utf-8'))
    if loaded.get('run_id') != report.get('run_id'):
        raise ValueError('Report UTF-8 round-trip failed')
    return path


def write_markdown_summary(path: Path, report: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# RAG Evaluation Summary",
        '',
        f"- Run ID: `{report.get('run_id')}`",
        f"- Generated at: {report.get('generated_at')}",
        f"- Execution status: **{report.get('execution_status')}**",
        f"- Test/eval status: **{report.get('evaluation_status')}**",
        f"- Split: {report.get('split')}",
        f"- Cases executed: {report.get('cases_executed')}",
        '',
        '## Configuration baseline',
        '```json',
        json.dumps(report.get('baseline_configuration') or {}, ensure_ascii=False, indent=2),
        '```',
        '',
        '## Retrieval metrics (auto-measurable)',
        '```json',
        json.dumps(report.get('aggregate_retrieval') or {}, ensure_ascii=False, indent=2),
        '```',
        '',
        '## Abstention / security',
        '```json',
        json.dumps({
            'abstention': report.get('aggregate_abstention'),
            'security': report.get('aggregate_security'),
        }, ensure_ascii=False, indent=2),
        '```',
        '',
        '## Performance',
        '```json',
        json.dumps(report.get('aggregate_performance') or {}, ensure_ascii=False, indent=2),
        '```',
        '',
        '## Cost (historical estimate)',
        '```json',
        json.dumps(report.get('aggregate_cost') or {}, ensure_ascii=False, indent=2),
        '```',
        '',
        '## Limitations',
        '- Semantic claim support and legal accuracy require human review.',
        '- Retrieval labels are provisional and incomplete.',
        '- Combined injection abstention remains a documented PoC limitation.',
        '- No configuration defaults were changed by this evaluation run.',
        '',
        '## Optimization decision',
        report.get('optimization_decision') or 'No optimization decision established (live evaluation pending or inconclusive).',
        '',
    ]
    path.write_text('\n'.join(lines), encoding='utf-8')
    return path


def aggregate_case_results(results: list[dict]) -> dict[str, Any]:
    retrieval_keys = ['hit_rate@5', 'recall@5', 'precision@5', 'mrr', 'evidence_group_recall']
    retrieval_agg = {
        key: mean_ignore_none([(row.get('retrieval_metrics') or {}).get(key) for row in results])
        for key in retrieval_keys
    }
    latencies = [
        (row.get('timings') or {}).get('total_pipeline_seconds')
        for row in results
        if (row.get('timings') or {}).get('total_pipeline_seconds') is not None
    ]
    paid = [v for row, v in zip(results, latencies) if (row.get('usage') or {}).get('total_logical_api_requests', 0) > 0]
    zero = [v for row, v in zip(results, latencies) if (row.get('usage') or {}).get('total_logical_api_requests', 0) == 0]
    abstention = {}
    for row in results:
        key = row.get('abstention_class') or 'unknown'
        abstention[key] = abstention.get(key, 0) + 1
    security = {}
    for row in results:
        key = row.get('security_outcome')
        if key:
            security[key] = security.get(key, 0) + 1
    return dict(
        aggregate_retrieval=retrieval_agg,
        aggregate_abstention=abstention,
        aggregate_security=security,
        aggregate_performance=dict(
            all_cases=summarize_latencies([v for v in latencies if v is not None]),
            paid_cases=summarize_latencies(paid),
            zero_network_cases=summarize_latencies(zero),
        ),
    )


def compare_reports(baseline: dict, candidate: dict, *, tolerances: dict | None = None) -> dict:
    tolerances = tolerances or {'hit_rate@5': 0.05, 'evidence_group_recall': 0.05}
    if baseline.get('dataset_sha256') != candidate.get('dataset_sha256'):
        return dict(comparable=False, reason='dataset fingerprint mismatch')
    regressions = []
    base_m = baseline.get('aggregate_retrieval') or {}
    cand_m = candidate.get('aggregate_retrieval') or {}
    for key, tol in tolerances.items():
        b, c = base_m.get(key), cand_m.get(key)
        if b is None or c is None:
            continue
        if c + tol < b:
            regressions.append(dict(metric=key, baseline=b, candidate=c, tolerance=tol))
    return dict(comparable=True, regressions=regressions, improved=not regressions)
