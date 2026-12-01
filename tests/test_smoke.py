"""Budget enforcement and dry-run entry points must never contact the network."""
import unittest
from unittest.mock import patch, Mock
from scripts.test_embeddings import enforce_budget, main, select_records, run
from scripts.check_provider import main as provider_main
from ai.api_client import ProviderError
from config import ROOT, Settings


class SmokeTests(unittest.TestCase):
    def test_mocked_full_smoke_and_semantic_failure(self):
        rows = select_records(ROOT / 'data/processed/legal_rag_demo_candidates.jsonl')
        vectors = [[float(i == j) for j in range(5)] for i in range(5)]
        engine = Mock()
        engine.embed_document.return_value = [1.0] * 4096
        engine.embed_documents.return_value = vectors
        engine.usage = []
        for expected_result, queries in ((True, [vectors[0], vectors[2]]),
                                         (False, [vectors[1], vectors[1]])):
            engine.embed_query.side_effect = queries
            with patch('builtins.print'):
                self.assertEqual(run(Settings(api_key=''), rows, engine), expected_result)

    def test_live_budget_rejected_before_embedding(self):
        engine = Mock()
        with self.assertRaises(ValueError):
            run(Settings(api_key='', test_max_texts=7), [{}] * 5, engine)
        engine.embed_document.assert_not_called()

    def test_budget(self):
        enforce_budget(8, 20)
        for planned, limit in ((21, 100), (8, 7)):
            with self.assertRaises(ValueError):
                enforce_budget(planned, limit)

    def test_real_samples(self):
        rows = select_records(ROOT / 'data/processed/legal_rag_demo_candidates.jsonl')
        self.assertEqual(len(rows), 5)
        self.assertEqual(len({r['id'] for r in rows}), 5)

    def test_default_no_network(self):
        with patch('socket.socket.connect', side_effect=AssertionError('Network forbidden')), \
             patch('scripts.test_embeddings.load_settings', return_value=Settings(api_key='')), \
             patch('scripts.check_provider.load_settings', return_value=Settings(api_key='')):
            self.assertEqual(main([]), 0)
            self.assertEqual(provider_main([]), 0)

    def test_live_provider_failure_reports_reason_and_nonzero_exit(self):
        settings = Settings(api_key='')
        engine = Mock()
        engine.usage = [dict(requested_model=settings.embedding_model,
                             returned_model='Qwen/Qwen3-Embedding-8B', success=False)]
        engine.api = Mock()
        printed = []

        def fake_run(*_args, **_kwargs):
            raise ProviderError(
                "Model identifier mismatch: requested 'qwen/qwen3-embedding-8b', "
                "returned 'Qwen/Qwen3-Embedding-8B'"
            )

        with patch('scripts.test_embeddings.load_settings', return_value=settings), \
             patch('scripts.test_embeddings.select_records', return_value=[{'id': '1'}] * 5), \
             patch('scripts.test_embeddings.Embedder', return_value=engine), \
             patch('scripts.test_embeddings.run', side_effect=fake_run), \
             patch('builtins.print', side_effect=lambda *args, **kwargs: printed.append(' '.join(map(str, args)))):
            self.assertEqual(main(['--live']), 1)
        joined = '\n'.join(printed)
        self.assertIn('Model identifier mismatch', joined)
        self.assertIn('FAIL:', joined)
