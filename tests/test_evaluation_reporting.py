"""Evaluation reporting and UTF-8 persistence tests."""
import json
import tempfile
import unittest
from pathlib import Path

from evaluation.experiments import CandidatePool, apply_experiment
from evaluation.faithfulness import ClaimReview, empty_claim_scaffold
from evaluation.reporting import compare_reports, write_json_report, write_markdown_summary


class EvaluationReportingTests(unittest.TestCase):
    def test_utf8_persian_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'report.json'
            report = {
                'run_id': 'run-1',
                'question': 'قرارداد خصوصی تحت چه شرایطی اعتبار قانونی دارد؟',
                'answer': 'اهلیت طرفین شرط صحت معامله است.',
            }
            write_json_report(path, report)
            raw = path.read_bytes()
            self.assertNotIn(b'\\u', raw)  # ensure_ascii=False
            loaded = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(loaded['question'], report['question'])
            self.assertEqual(loaded['answer'], report['answer'])
            md = write_markdown_summary(Path(tmp) / 'summary.md', {
                'run_id': 'run-1',
                'generated_at': 'now',
                'execution_status': 'PLANNED',
                'evaluation_status': 'PENDING_LIVE',
                'split': 'development',
                'cases_executed': 0,
                'optimization_decision': 'No optimization decision established.',
            })
            self.assertTrue(md.is_file())

    def test_compare_reports_detects_regression(self):
        baseline = {
            'dataset_sha256': 'abc',
            'aggregate_retrieval': {'hit_rate@5': 1.0, 'evidence_group_recall': 1.0},
        }
        candidate = {
            'dataset_sha256': 'abc',
            'aggregate_retrieval': {'hit_rate@5': 0.8, 'evidence_group_recall': 1.0},
        }
        result = compare_reports(baseline, candidate)
        self.assertTrue(result['comparable'])
        self.assertTrue(any(row['metric'] == 'hit_rate@5' for row in result['regressions']))

    def test_experiment_candidate_reuse(self):
        pool = CandidatePool(
            case_id='c1',
            question='q',
            ranked=[
                {'record_id': 'a', 'similarity': 0.9},
                {'record_id': 'b', 'similarity': 0.55},
                {'record_id': 'c', 'similarity': 0.3},
            ],
            embedding_usage={'logical_api_requests': 1},
            effective_mode='semantic',
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
        )
        result = apply_experiment(pool, top_k=2, threshold=0.5)
        self.assertEqual(result['retrieved_record_ids'], ['a', 'b'])
        self.assertTrue(result['embedding_reused'])
        self.assertFalse(result['fresh_embedding'])

    def test_claim_scaffold_pending(self):
        rows = empty_claim_scaffold('ادعای حقوقی')
        self.assertEqual(rows[0]['assessment'], 'NOT_ASSESSABLE')
        self.assertEqual(rows[0]['review_method'], 'pending_human_review')
        with self.assertRaises(ValueError):
            ClaimReview('C1', 'x', assessment='WRONG').validated()
