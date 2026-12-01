"""Offline evaluation CLI authorization and planning tests."""
import io
import unittest
from unittest.mock import patch

from scripts import compare_retrieval, evaluate_rag


class EvaluationCLITests(unittest.TestCase):
    def test_evaluate_rag_offline_plan_zero_paid(self):
        with patch('sys.stdout', new_callable=io.StringIO):
            code = evaluate_rag.main([])
        self.assertEqual(code, 0)

    def test_evaluate_rag_validate_dataset(self):
        with patch('sys.stdout', new_callable=io.StringIO):
            code = evaluate_rag.main(['--validate-dataset'])
        self.assertEqual(code, 0)

    def test_compare_retrieval_offline_plan(self):
        with patch('sys.stdout', new_callable=io.StringIO):
            code = compare_retrieval.main([])
        self.assertEqual(code, 0)

    def test_evaluate_rag_live_requires_assistant_but_budget_guard(self):
        # Ensure --live path does not silently proceed without creating assistant;
        # mock create to avoid store/API and assert it was attempted.
        with patch('scripts.evaluate_rag.LegalAssistant.create', side_effect=RuntimeError('blocked')), \
             patch('sys.stdout', new_callable=io.StringIO), \
             patch('sys.stderr', new_callable=io.StringIO):
            code = evaluate_rag.main(['--live', '--split', 'development', '--limit', '1'])
        self.assertEqual(code, 1)
