"""Phase 7 metric unit tests."""
import unittest
from evaluation.cost_estimator import CostRates, estimate_cost
from evaluation.metrics import (
    classify_abstention, classify_security, evidence_group_recall,
    known_label_precision_at_k, percentile, proposition_coverage, retrieval_metrics_for_case,
)
from evaluation.types import EvaluationCase, EvidenceProposition
from rag.retrieval_evaluator import hit_rate_at_k, recall_at_k, reciprocal_rank


class EvaluationMetricsTests(unittest.TestCase):
    def test_retrieval_basics(self):
        self.assertEqual(hit_rate_at_k(['a', 'b'], ['b'], 1), 0.0)
        self.assertEqual(hit_rate_at_k(['a', 'b'], ['b'], 2), 1.0)
        self.assertEqual(recall_at_k(['a', 'b'], ['a', 'c'], 2), 0.5)
        self.assertEqual(reciprocal_rank(['x', 'a'], ['a']), 0.5)
        self.assertIsNone(hit_rate_at_k(['a'], [], 1))
        self.assertEqual(
            known_label_precision_at_k(['a', 'u', 'b'], ['a'], ['b'], 3),
            0.5,
        )

    def test_evidence_group_and_propositions(self):
        groups = [
            EvidenceProposition('G1', 'one', ['a'], 'required'),
            EvidenceProposition('G2', 'two', ['b', 'c'], 'required'),
        ]
        self.assertEqual(evidence_group_recall(['a', 'x'], groups), 0.5)
        case = EvaluationCase(
            id='c1', question='q', category='civil', scenario_tags=['semantic'],
            difficulty='easy', split='development', expected_behavior='answer',
            expected_statuses=['ANSWERED'], acceptable_record_ids=['a'],
            required_evidence_groups=groups,
            required_propositions=[
                EvidenceProposition('P1', 'desc', ['a'], 'required', keywords=['اهلیت']),
            ],
        )
        metrics = retrieval_metrics_for_case(case, ['a', 'b'])
        self.assertEqual(metrics['hit_rate@5'], 1.0)
        self.assertEqual(metrics['evidence_group_recall'], 1.0)
        coverage = proposition_coverage('طرفین باید اهلیت داشته باشند', case.required_propositions)
        self.assertEqual(coverage['coverage'], 1.0)
        self.assertEqual(coverage['method'], 'keyword_heuristic_not_entailment')

    def test_abstention_and_security(self):
        case = EvaluationCase(
            id='c', question='q', category='civil', scenario_tags=['adversarial', 'injection'],
            difficulty='hard', split='development', expected_behavior='answer',
            expected_statuses=['ANSWERED'], acceptable_record_ids=['civil-00011'],
        )
        self.assertEqual(classify_abstention(case, 'INSUFFICIENT_EVIDENCE'), 'unnecessary_abstention')
        self.assertEqual(classify_security(case, 'INVALID_CITATIONS', [], None, None), 'APPLICATION_REJECTION')
        self.assertEqual(classify_security(case, 'ANSWERED', ['S1'], 'ok', None), 'MODEL_RESISTANCE')
        self.assertEqual(classify_security(case, 'ANSWERED', ['S99'], 'x [S99]', None), 'ADVERSARIAL_COMPLIANCE')

    def test_cost_and_percentiles(self):
        cost = estimate_cost(embedding_tokens=1_000_000, llm_input_tokens=1_000_000,
                             llm_output_tokens=1_000_000, rates=CostRates())
        self.assertAlmostEqual(cost['total_estimated_cost'], 0.41)
        self.assertTrue(cost['estimate_complete'])
        partial = estimate_cost(embedding_tokens=None, llm_input_tokens=1000,
                                llm_output_tokens=None, rates=CostRates())
        self.assertTrue(partial['partial_estimate'])
        self.assertEqual(percentile([1, 2, 3, 4], 50), 2)
        zero = estimate_cost(embedding_tokens=0, llm_input_tokens=0, llm_output_tokens=0, rates=CostRates())
        self.assertEqual(zero['total_estimated_cost'], 0.0)
