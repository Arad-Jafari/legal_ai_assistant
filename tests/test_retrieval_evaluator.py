"""Retrieval metric and evaluation budget tests."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from config import Settings
from rag.retrieval_evaluator import (
    EvaluationCase,
    RetrievalEvaluator,
    hit_rate_at_k,
    load_evaluation_cases,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
    apply_threshold_filter,
)
from rag.retrieval_types import RetrievalResponse, RetrievedPassage, SourceReference


class MetricTests(unittest.TestCase):
    def test_metrics(self):
        retrieved = ['a', 'b', 'c']
        relevant = ['b', 'd']
        self.assertEqual(hit_rate_at_k(retrieved, relevant, 2), 1.0)
        self.assertEqual(recall_at_k(retrieved, relevant, 2), 0.5)
        self.assertEqual(precision_at_k(retrieved, relevant, 2), 0.5)
        self.assertEqual(reciprocal_rank(retrieved, relevant), 0.5)
        self.assertIsNone(hit_rate_at_k(retrieved, [], 2))
        self.assertEqual(precision_at_k([], relevant, 3), 0.0)

    def test_threshold_reuse(self):
        ranked = [dict(record_id='a', similarity=0.8), dict(record_id='b', similarity=0.4)]
        self.assertEqual([r['record_id'] for r in apply_threshold_filter(ranked, 0.5)], ['a'])


class EvaluatorTests(unittest.TestCase):
    def test_load_and_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'eval.jsonl'
            rows = [
                dict(query_id='q1', query='ماده 10 قانون مدنی', category='civil',
                     expected_record_ids=['civil-10'], expected_behavior='exact_lookup',
                     query_type='exact', split='dev', label_status='provisional', mode='exact'),
                dict(query_id='q2', query='پرسش', category='civil', expected_record_ids=['civil-10'],
                     expected_behavior='retrieve_relevant_evidence', query_type='semantic',
                     split='holdout', label_status='provisional'),
            ]
            path.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in rows), encoding='utf-8')
            cases = load_evaluation_cases(path)
            self.assertEqual(len(cases), 2)
            settings = Settings(api_key='', retrieval_eval_max_queries=1)
            evaluator = RetrievalEvaluator(settings, Mock())
            with self.assertRaises(ValueError):
                evaluator.evaluate(cases, allow_embeddings=True)
            planned = evaluator.evaluate(cases, allow_embeddings=False, limit=1)
            self.assertEqual(planned['status'], 'PLANNED')

    def test_evaluate_case_metrics_and_failure(self):
        settings = Settings(api_key='')
        retriever = Mock()
        passage = RetrievedPassage(
            record_id='civil-10', text='text', metadata={}, rank=1, distance=0.2, similarity=0.8,
            match_type='semantic', source_reference=SourceReference(record_id='civil-10'),
            ranking_reason='test',
        )
        retriever.retrieve.return_value = RetrievalResponse(
            original_query='q', normalized_query='q', mode='semantic', effective_mode='semantic',
            passages=[passage], detected_references=[], evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            candidate_count=1, returned_count=1, usage=dict(logical_api_requests=1), timings={},
        )
        evaluator = RetrievalEvaluator(settings, retriever)
        case = EvaluationCase(
            query_id='q1', query='q', category='civil', expected_record_ids=['civil-10'],
            expected_behavior='retrieve_relevant_evidence', query_type='semantic', split='dev',
            label_status='provisional',
        )
        row = evaluator.evaluate_case(case, allow_embeddings=True)
        self.assertEqual(row['metrics']['hit_rate_at_k'], 1.0)
        self.assertEqual(row['metrics']['mrr'], 1.0)
        retriever.retrieve.side_effect = RuntimeError('boom')
        # Non-retrieval exceptions should not be fabricated as success metrics.
        from rag.retrieval_types import RetrievalError
        retriever.retrieve.side_effect = RetrievalError('db failed')
        failed = evaluator.evaluate_case(case, allow_embeddings=True)
        self.assertEqual(failed['status'], 'failed')
