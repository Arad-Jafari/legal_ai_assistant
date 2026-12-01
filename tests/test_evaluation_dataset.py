"""Evaluation dataset validation tests."""
import unittest
from pathlib import Path
from config import Settings
from evaluation.dataset import load_rag_evaluation_cases, validate_rag_evaluation_dataset


class EvaluationDatasetTests(unittest.TestCase):
    def test_dataset_validates_against_corpus(self):
        settings = Settings(api_key='')
        path = settings.rag_eval_path
        self.assertTrue(path.is_file())
        cases = load_rag_evaluation_cases(path)
        self.assertEqual(len(cases), 60)
        self.assertEqual(sum(1 for case in cases if case.split == 'development'), 40)
        self.assertEqual(sum(1 for case in cases if case.split == 'holdout'), 20)
        self.assertTrue(any(case.id == 'civil-contract-validity-001' for case in cases))
        self.assertTrue(any('regression_attribution' in case.scenario_tags for case in cases))
        validation = validate_rag_evaluation_dataset(path, settings.data_path, settings.ingest_expected_records)
        self.assertTrue(validation['valid'], validation['errors'][:5])
        self.assertFalse(any(case.reused_from_phase4 and case.split == 'holdout' for case in cases))
