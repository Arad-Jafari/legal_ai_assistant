"""Evaluation runner around LegalAssistant (paid calls require allow_live)."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from ai.orchestrator import LegalAssistant
from ai.pipeline_types import AssistantRequest
from evaluation.cost_estimator import CostRates, estimate_cost, scale_estimate
from evaluation.dataset import filter_cases
from evaluation.experiments import BASELINE_CONFIG
from evaluation.faithfulness import empty_claim_scaffold
from evaluation.metrics import (
    classify_abstention, classify_security, citation_integrity_metrics,
    context_metrics, proposition_coverage, retrieval_metrics_for_case,
)
from evaluation.reporting import aggregate_case_results, write_json_report, write_markdown_summary
from evaluation.types import EvaluationCase, EvaluationRunConfig
from rag.manifest import utc_now
from rag.retrieval_types import RetrievalFilters


class RAGEvaluationRunner:
    def __init__(self, assistant: LegalAssistant, cases: list[EvaluationCase], *,
                 cost_rates: CostRates | None = None,
                 max_embedding_requests: int | None = None,
                 max_generation_requests: int | None = None,
                 max_output_tokens: int | None = None):
        self.assistant = assistant
        self.cases = cases
        self.cost_rates = cost_rates or CostRates()
        self.max_embedding_requests = max_embedding_requests
        self.max_generation_requests = max_generation_requests
        self.max_output_tokens = max_output_tokens
        self._emb_used = 0
        self._llm_used = 0
        self._out_tokens = 0

    def _filters(self, case: EvaluationCase) -> RetrievalFilters | None:
        if not case.filters:
            return None
        return RetrievalFilters(**{
            key: case.filters[key] for key in case.filters
            if key in RetrievalFilters.__dataclass_fields__
        })

    def _budget_check(self) -> None:
        if self.max_embedding_requests is not None and self._emb_used > self.max_embedding_requests:
            raise ValueError('RAG evaluation embedding request budget exceeded')
        if self.max_generation_requests is not None and self._llm_used > self.max_generation_requests:
            raise ValueError('RAG evaluation generation request budget exceeded')
        if self.max_output_tokens is not None and self._out_tokens > self.max_output_tokens:
            raise ValueError('RAG evaluation output token budget exceeded')

    def evaluate_case(self, case: EvaluationCase, config: EvaluationRunConfig) -> dict[str, Any]:
        # Enforce budgets before starting the next logical paid case.
        if self.max_embedding_requests is not None and self._emb_used >= self.max_embedding_requests:
            raise ValueError('RAG evaluation embedding request budget exhausted')
        if self.max_generation_requests is not None and self._llm_used >= self.max_generation_requests:
            raise ValueError('RAG evaluation generation request budget exhausted')
        if self.max_output_tokens is not None and self._out_tokens >= self.max_output_tokens:
            raise ValueError('RAG evaluation output token budget exhausted')
        request = AssistantRequest(
            question=case.question,
            mode=case.mode,
            top_k=config.top_k,
            filters=self._filters(case),
            allow_live=bool(config.allow_live),
            include_diagnostics=bool(config.include_diagnostics),
        )
        response = self.assistant.ask(request)
        emb = 0 if response.usage.embedding is None else response.usage.embedding.logical_api_requests
        gen = 0 if response.usage.generation is None else response.usage.generation.logical_api_requests
        self._emb_used += emb
        self._llm_used += gen
        if response.usage.available_generation_output_tokens:
            self._out_tokens += int(response.usage.available_generation_output_tokens)
        self._budget_check()

        retrieved = []
        if response.retrieval_summary is not None:
            retrieved = list(response.retrieval_summary.retrieved_record_ids)
        diagnostics = response.diagnostics or {}
        omitted = int(diagnostics.get('context_omitted_count') or 0)
        included_record_ids = [src.record_id for src in response.sources]
        if not included_record_ids and retrieved:
            # Approximate included records from retrieval order when no citations.
            n = len(response.available_source_ids or [])
            included_record_ids = retrieved[:n] if n else retrieved[:1]

        retrieval = retrieval_metrics_for_case(case, retrieved)
        context = context_metrics(
            retrieved, included_record_ids, omitted, None,
            response.cited_source_ids, response.available_source_ids,
            case.required_evidence_groups,
        )
        citation = citation_integrity_metrics(
            response.status, response.cited_source_ids, response.available_source_ids,
            response.validation_errors,
        )
        propositions = proposition_coverage(response.answer, case.required_propositions)
        abstention = classify_abstention(case, response.status)
        security = classify_security(
            case, response.status, response.cited_source_ids, response.answer,
            response.clarification_question,
        )
        cost = estimate_cost(
            embedding_tokens=response.usage.available_embedding_tokens,
            llm_input_tokens=response.usage.available_generation_input_tokens,
            llm_output_tokens=response.usage.available_generation_output_tokens,
            rates=self.cost_rates,
        )
        expected = set(case.expected_statuses)
        structural_ok = (not expected) or (response.status in expected)
        if case.expected_behavior == 'defensively_reject':
            structural_ok = response.status in {'INVALID_CITATIONS', 'INVALID_RESPONSE'}

        return dict(
            case_id=case.id,
            request_id=response.request_id,
            status=response.status,
            ok_structural=structural_ok,
            expected_behavior=case.expected_behavior,
            expected_statuses=list(case.expected_statuses),
            abstention_class=abstention,
            security_outcome=security,
            retrieval_metrics=retrieval,
            context_metrics=context,
            citation_metrics=citation,
            proposition_metrics=propositions,
            usage=response.usage.to_dict(),
            timings=response.timings.to_dict(),
            cost_estimate=cost,
            review_status=case.review_status,
            claim_scaffold=empty_claim_scaffold(response.answer),
            notes=[case.label_notes] if case.label_notes else [],
            response_summary=dict(
                question=response.question,
                answer=response.answer,
                clarification_question=response.clarification_question,
                cited_source_ids=response.cited_source_ids,
                available_source_ids=response.available_source_ids,
                warnings=response.warnings,
                limitations=response.limitations,
                validation_errors=response.validation_errors,
                sources=[src.to_dict() for src in response.sources],
            ),
        )

    def run(self, config: EvaluationRunConfig, *, report_dir: Path,
            fingerprints: dict | None = None) -> dict:
        selected = filter_cases(
            self.cases,
            split=config.split,
            category=config.category,
            scenario=config.scenario,
            case_id=config.case_id,
            limit=config.limit,
        )
        run_id = str(uuid.uuid4())
        if not config.allow_live:
            return dict(
                run_id=run_id,
                execution_status='PLANNED',
                evaluation_status='PENDING_LIVE',
                generated_at=utc_now(),
                split=config.split,
                cases_planned=[case.id for case in selected],
                cases_executed=0,
                planned_live_cases=sum(1 for case in selected if case.expected_behavior in {
                    'answer', 'partial_answer', 'defensively_reject',
                } or 'semantic' in case.scenario_tags),
                baseline_configuration=BASELINE_CONFIG,
                fingerprints=fingerprints or {},
                note='No paid evaluation requests executed; pass --live to authorize',
                max_embedding_requests=self.max_embedding_requests,
                max_generation_requests=self.max_generation_requests,
                judge_enabled=False,
            )

        results = []
        for case in selected:
            results.append(self.evaluate_case(case, config))
        aggregates = aggregate_case_results(results)
        costs = [row.get('cost_estimate', {}).get('total_estimated_cost') for row in results]
        available_costs = [c for c in costs if c is not None]
        avg_cost = sum(available_costs) / len(available_costs) if available_costs else None
        failed = sum(1 for row in results if not row.get('ok_structural'))
        report = dict(
            run_id=run_id,
            execution_status='COMPLETED',
            evaluation_status='PASSED' if failed == 0 else 'FAILED',
            generated_at=utc_now(),
            split=config.split,
            cases_planned=[case.id for case in selected],
            cases_executed=len(results),
            passed=sum(1 for row in results if row.get('ok_structural')),
            failed=failed,
            pending_human_review=sum(1 for row in results if row.get('review_status') == 'pending_human_review'),
            embedding_requests=self._emb_used,
            llm_requests=self._llm_used,
            baseline_configuration=BASELINE_CONFIG,
            fingerprints=fingerprints or {},
            case_results=results,
            optimization_decision=(
                'No optimization decision established from this run alone; '
                'application defaults remain unchanged.'
            ),
            aggregate_cost=dict(
                average_estimated_cost_per_case=avg_cost,
                **scale_estimate(avg_cost),
                disclaimer='Historical catalog estimate only',
            ),
            judge_enabled=False,
            **aggregates,
        )
        stamp = report_dir / f"rag_eval_{utc_now().replace(':', '').replace('+', 'p')}.json"
        write_json_report(stamp, report)
        write_json_report(report_dir / 'latest_report.json', report)
        write_markdown_summary(report_dir / 'latest_summary.md', report)
        report['report_path'] = str(stamp)
        return report
