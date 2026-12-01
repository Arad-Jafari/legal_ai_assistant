"""Bounded live pilot for evaluation/cases/prompt_quality_live_pilot.jsonl.

Owner-authorized Phase 10 live evaluation helper.
Enforces hard remote budgets (generation + embedding) including SDK retries by
disabling provider retries for the duration of the run.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

from ai.orchestrator import LegalAssistant
from ai.pipeline_types import AssistantRequest
from ai.prompt_builder import load_system_prompt
from config import load_settings


PILOT_PATH = Path('evaluation/cases/prompt_quality_live_pilot.jsonl')
DEFAULT_REPORT = Path('storage/evaluation/rag/prompt_quality_live_pilot_latest.json')


def _configure_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass


def load_pilot_cases(path: Path) -> list[dict]:
    cases = []
    for line_number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip():
            continue
        raw = json.loads(line)
        if 'case_id' not in raw or 'question' not in raw:
            raise ValueError(f'Invalid pilot case at line {line_number}')
        cases.append(raw)
    if not cases:
        raise ValueError('Pilot dataset is empty')
    return cases


def main(argv=None) -> int:
    _configure_stdout()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Authorize paid remote inference')
    parser.add_argument('--limit', type=int, default=8)
    parser.add_argument('--skip', type=int, default=0, help='Skip first N cases (for split browser budget)')
    parser.add_argument('--case-id', action='append', dest='case_ids', default=[])
    parser.add_argument('--max-generation-requests', type=int, default=8)
    parser.add_argument('--max-embedding-requests', type=int, default=8)
    parser.add_argument('--report-path', type=Path, default=DEFAULT_REPORT)
    parser.add_argument('--dataset', type=Path, default=PILOT_PATH)
    args = parser.parse_args(argv)

    cases = load_pilot_cases(args.dataset)
    if args.case_ids:
        wanted = set(args.case_ids)
        cases = [c for c in cases if c['case_id'] in wanted]
    else:
        cases = cases[args.skip: args.skip + args.limit]

    settings = load_settings()
    prompt = load_system_prompt(settings.llm_system_prompt_path)

    plan = dict(
        execution_status='PLANNED',
        evaluation_status='PENDING_LIVE',
        dataset=str(args.dataset),
        cases_planned=[c['case_id'] for c in cases],
        planned_case_count=len(cases),
        max_generation_requests=args.max_generation_requests,
        max_embedding_requests=args.max_embedding_requests,
        retries_disabled_for_budget=True,
        system_prompt_effective_sha256=prompt.effective_sha256,
        llm_model=settings.llm_model,
        embedding_model=settings.embedding_model,
        note='Pass --live to authorize paid pilot requests',
    )
    if not args.live:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0

    if len(cases) > args.max_generation_requests:
        print('FAIL: case count exceeds generation budget', file=sys.stderr)
        return 1

    # Disable retries so one logical attempt == one remote attempt for budget accounting.
    settings = replace(settings, llm_max_retries=0, max_retries=0)

    assistant = None
    emb_used = 0
    gen_used = 0
    results = []
    started = time.perf_counter()
    try:
        assistant = LegalAssistant.create(settings)
        for case in cases:
            if emb_used >= args.max_embedding_requests or gen_used >= args.max_generation_requests:
                results.append({
                    'case_id': case['case_id'],
                    'status': 'BUDGET_EXHAUSTED',
                    'skipped': True,
                })
                break
            case_started = time.perf_counter()
            response = assistant.ask(AssistantRequest(
                question=case['question'],
                allow_live=True,
            ))
            emb = int(response.usage.embedding.logical_api_requests if response.usage.embedding else 0)
            gen = int(response.usage.generation.logical_api_requests if response.usage.generation else 0)
            emb_used += emb
            gen_used += gen
            case_latency = time.perf_counter() - case_started
            cited = [
                {
                    'source_id': s.source_id,
                    'record_id': s.record_id,
                    'law_name': s.law_name,
                    'instrument_label': s.instrument_label,
                    'article_label': s.article_label,
                    'article_number': s.article_number,
                    'page_start': s.page_start,
                    'page_end': s.page_end,
                    'source_url': s.source_url,
                    'legal_status': s.legal_status,
                    'requires_review': s.requires_review,
                }
                for s in (response.sources or [])
            ]
            summary = response.retrieval_summary
            retrieved_ids = list(summary.retrieved_record_ids) if summary else []
            diagnostics = response.diagnostics or {}
            results.append({
                'case_id': case['case_id'],
                'question': case['question'],
                'domain': case.get('domain'),
                'expected_behavior': case.get('expected_behavior'),
                'notes': case.get('notes'),
                'status': response.status,
                'answer': response.answer,
                'clarification_question': response.clarification_question,
                'limitations': list(response.limitations or []),
                'warnings': list(response.warnings or []),
                'cited_source_ids': list(response.cited_source_ids or []),
                'available_source_ids': list(response.available_source_ids or []),
                'cited_sources': cited,
                'retrieved_record_ids': retrieved_ids,
                'retrieval_mode': summary.effective_mode if summary else None,
                'evidence_status': summary.evidence_status if summary else None,
                'validation_errors': list(response.validation_errors or []),
                'diagnostics': diagnostics,
                'embedding_logical_requests': emb,
                'generation_logical_requests': gen,
                'usage': asdict(response.usage),
                'timings': asdict(response.timings),
                'case_latency_seconds': round(case_latency, 3),
                'system_prompt_effective_sha256': response.system_prompt_effective_sha256,
            })
            print(
                f"CASE {case['case_id']}: status={response.status} "
                f"emb={emb} gen={gen} total_emb={emb_used} total_gen={gen_used}",
                flush=True,
            )
            if emb_used > args.max_embedding_requests or gen_used > args.max_generation_requests:
                print('FAIL: remote request budget exceeded', file=sys.stderr)
                break
    finally:
        if assistant is not None:
            assistant.close()

    report = dict(
        execution_status='COMPLETED',
        evaluation_status='COMPLETED_FOR_OWNER_REVIEW',
        dataset=str(args.dataset),
        cases_executed=[r['case_id'] for r in results if not r.get('skipped')],
        embedding_logical_requests=emb_used,
        generation_logical_requests=gen_used,
        max_generation_requests=args.max_generation_requests,
        max_embedding_requests=args.max_embedding_requests,
        retries_disabled_for_budget=True,
        system_prompt_effective_sha256=prompt.effective_sha256,
        llm_model=settings.llm_model,
        embedding_model=settings.embedding_model,
        total_wall_seconds=round(time.perf_counter() - started, 3),
        estimated_cost_note=(
            'Estimated from returned usage tokens when present; '
            'do not invent provider invoices.'
        ),
        case_results=results,
    )
    args.report_path.parent.mkdir(parents=True, exist_ok=True)
    args.report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({
        'report_path': str(args.report_path),
        'embedding_logical_requests': emb_used,
        'generation_logical_requests': gen_used,
        'cases_executed': report['cases_executed'],
        'evaluation_status': report['evaluation_status'],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
