"""CLI safety and argument tests; no paid requests."""
import json
import unittest
from unittest.mock import Mock, patch
from config import Settings
from rag.retrieval_types import RetrievalAuthorizationError, RetrievalResponse
from scripts.search_legal import main as search_main
from scripts.evaluate_retrieval import main as eval_main


class RetrievalCLITests(unittest.TestCase):
    def test_search_requires_query(self):
        with self.assertRaises(SystemExit):
            search_main([])

    def test_search_authorization_exit_code(self):
        settings = Settings(api_key='')
        store = Mock()
        store.initialize.return_value = store
        retriever = Mock()
        retriever.retrieve.side_effect = RetrievalAuthorizationError('need live')
        with patch('scripts.search_legal.load_settings', return_value=settings), \
             patch('scripts.search_legal.load_dataset', return_value=Mock(checksum='x')), \
             patch('scripts.search_legal.build_manifest', return_value={}), \
             patch('scripts.search_legal.VectorStore', return_value=store), \
             patch('scripts.search_legal.Embedder', return_value=Mock(api=Mock())), \
             patch('scripts.search_legal.LegalRetriever', return_value=retriever), \
             patch('builtins.print'):
            self.assertEqual(search_main(['--query', 'قرارداد خصوصی', '--mode', 'semantic']), 2)

    def test_exact_search_json_without_live(self):
        settings = Settings(api_key='')
        store = Mock()
        store.initialize.return_value = store
        response = RetrievalResponse(
            original_query='ماده 10 قانون مدنی', normalized_query='ماده 10 قانون مدنی',
            mode='exact', effective_mode='exact', passages=[], detected_references=[],
            evidence_status='NO_RESULTS', candidate_count=0, returned_count=0,
            usage=dict(logical_api_requests=0), timings={},
        )
        retriever = Mock()
        retriever.retrieve.return_value = response
        printed = []
        with patch('scripts.search_legal.load_settings', return_value=settings), \
             patch('scripts.search_legal.load_dataset', return_value=Mock(checksum='x')), \
             patch('scripts.search_legal.build_manifest', return_value={}), \
             patch('scripts.search_legal.VectorStore', return_value=store), \
             patch('scripts.search_legal.Embedder', return_value=Mock(api=Mock())), \
             patch('scripts.search_legal.LegalRetriever', return_value=retriever), \
             patch('builtins.print', side_effect=lambda *a, **k: printed.append(a[0] if a else '')):
            code = search_main(['--query', 'ماده 10 قانون مدنی', '--mode', 'exact', '--json'])
        self.assertEqual(code, 0)
        payload = json.loads('\n'.join(str(x) for x in printed if isinstance(x, str) and x.strip().startswith('{')))
        self.assertEqual(payload['mode'], 'exact')
        self.assertEqual(retriever.retrieve.call_args.args[0].allow_embeddings, False)

    def test_evaluate_dry_run(self):
        settings = Settings(api_key='')
        with patch('scripts.evaluate_retrieval.load_settings', return_value=settings), \
             patch('scripts.evaluate_retrieval.load_evaluation_cases', return_value=[
                 type('C', (), {'query_id': 'q1', 'split': 'dev'})(),
             ]), \
             patch('scripts.evaluate_retrieval.dataset_fingerprint', return_value='abc'), \
             patch('builtins.print') as printer:
            self.assertEqual(eval_main([]), 0)
            printed = printer.call_args.args[0]
            self.assertIn('PLANNED', printed)
