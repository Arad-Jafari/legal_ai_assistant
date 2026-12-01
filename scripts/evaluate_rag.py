"""Offline/live RAG evaluation CLI. Paid runs require --live."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from ai.orchestrator import LegalAssistant
from ai.prompt_builder import load_system_prompt
from config import QUERY_INSTRUCTION, load_settings
from evaluation.cost_estimator import CostRates
from evaluation.dataset import (
    build_dataset_manifest, filter_cases, load_rag_evaluation_cases, validate_rag_evaluation_dataset,
)
from evaluation.human_review import export_review_rows, write_review_csv_template
from evaluation.runner import RAGEvaluationRunner
from evaluation.types import EvaluationRunConfig
from rag.dataset_loader import fingerprint, load_dataset


def _configure_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass


def main(argv=None) -> int:
    _configure_stdout()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--validate-dataset', action='store_true')
    parser.add_argument('--split', choices=['development', 'holdout'])
    parser.add_argument('--category')
    parser.add_argument('--scenario')
    parser.add_argument('--case')
    parser.add_argument('--limit', type=int)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--export-review', action='store_true')
    parser.add_argument('--report-path')
    args = parser.parse_args(argv)

    settings = load_settings()
    dataset_path = settings.rag_eval_path
    report_dir = Path(args.report_path) if args.report_path else settings.rag_eval_report_path

    if args.validate_dataset:
        validation = validate_rag_evaluation_dataset(
            dataset_path, settings.data_path, settings.ingest_expected_records,
        )
        manifest = build_dataset_manifest(
            validation,
            version='rag_evaluation_v1',
            methodology=(
                'Corpus-grounded provisional labels from demo JSONL records; '
                'not independent legal expert review.'
            ),
        )
        Path('data/evaluation/rag_evaluation_manifest.json').write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8',
        )
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0 if validation['valid'] else 1

    cases = load_rag_evaluation_cases(dataset_path)
    prompt = load_system_prompt(settings.llm_system_prompt_path)
    fingerprints = dict(
        evaluation_dataset_sha256=hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
        corpus_sha256=load_dataset(settings.data_path, settings.ingest_expected_records).checksum,
        query_instruction_sha256=fingerprint(QUERY_INSTRUCTION),
        system_prompt_effective_sha256=prompt.effective_sha256,
        system_prompt_file_sha256=prompt.file_sha256,
        llm_model=settings.llm_model,
        embedding_model=settings.embedding_model,
    )
    selected = filter_cases(
        cases,
        split=args.split,
        category=args.category,
        scenario=args.scenario,
        case_id=args.case,
        limit=args.limit,
    )

    if not args.live:
        report = dict(
            execution_status='PLANNED',
            evaluation_status='PENDING_LIVE',
            split=args.split,
            cases_planned=[case.id for case in selected],
            planned_case_count=len(selected),
            max_embedding_requests=settings.rag_eval_max_embedding_requests,
            max_generation_requests=settings.rag_eval_max_generation_requests,
            max_output_tokens=settings.rag_eval_max_total_output_tokens,
            judge_enabled=False,
            judge_max_requests=settings.rag_eval_max_judge_requests,
            fingerprints=fingerprints,
            note='No paid evaluation requests executed; pass --live to authorize',
            estimated_cost='unavailable_until_usage_known',
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    assistant = None
    try:
        assistant = LegalAssistant.create(settings)
        runner = RAGEvaluationRunner(
            assistant,
            cases,
            cost_rates=CostRates(
                embedding_input_per_1m=settings.cost_embedding_input_per_1m,
                llm_input_per_1m=settings.cost_llm_input_per_1m,
                llm_output_per_1m=settings.cost_llm_output_per_1m,
                currency=settings.cost_currency,
            ),
            max_embedding_requests=settings.rag_eval_max_embedding_requests,
            max_generation_requests=settings.rag_eval_max_generation_requests,
            max_output_tokens=settings.rag_eval_max_total_output_tokens,
        )
        config = EvaluationRunConfig(
            split=args.split,
            category=args.category,
            scenario=args.scenario,
            case_id=args.case,
            limit=args.limit,
            allow_live=True,
            include_diagnostics=True,
        )
        report = runner.run(config, report_dir=report_dir, fingerprints=fingerprints)
        if args.export_review:
            export_review_rows(
                report.get('case_results') or [],
                settings.rag_eval_human_review_path / 'latest_review_export.json',
            )
            write_review_csv_template(settings.rag_eval_human_review_path / 'review_template.csv')
        payload = {k: report[k] for k in report if k != 'case_results'} if args.json else dict(
            execution_status=report.get('execution_status'),
            evaluation_status=report.get('evaluation_status'),
            cases_executed=report.get('cases_executed'),
            passed=report.get('passed'),
            failed=report.get('failed'),
            report_path=report.get('report_path'),
        )
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if report.get('evaluation_status') == 'PASSED' else 1
    except KeyboardInterrupt:
        print('Interrupted by user. Remote requests already in flight may still incur charges.', file=sys.stderr)
        return 130
    except Exception as error:  # noqa: BLE001
        print(f'FAIL: {type(error).__name__}: {error}', file=sys.stderr)
        return 1
    finally:
        if assistant is not None:
            assistant.close()


if __name__ == '__main__':
    raise SystemExit(main())
