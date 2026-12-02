"""CLI defaults, authorized boundaries, and missing-database verification."""
from dataclasses import replace
import unittest
from unittest.mock import patch, Mock
from tests.phase3_helpers import DatabaseFixture
from config import ROOT
from ingest import main
from scripts.check_vector_store import main as verify_main


class CLITests(DatabaseFixture, unittest.TestCase):
    def _v3_settings(self, **overrides):
        return replace(
            self.settings,
            data_path=ROOT / 'data/processed/legal_rag_all.jsonl',
            full_data_path=ROOT / 'data/processed/legal_rag_all.jsonl',
            collection_name='iranian_legal_gemini_embedding_001_v3',
            ingest_expected_records=3856,
            chroma_path=self.root / 'chroma' / 'v3',
            provider='gapgpt',
            embedding_model='gemini-embedding-001',
            dimensions=3072,
            **overrides,
        )

    def test_default_and_dry_run_no_writes_or_network(self):
        settings = self._v3_settings()
        with patch('ingest.load_settings', return_value=settings), \
             patch('ingest.Embedder', side_effect=AssertionError('No embeddings')), \
             patch('ingest.VectorStore', side_effect=AssertionError('No storage')), \
             patch('socket.socket.connect', side_effect=AssertionError('No network')), patch('builtins.print'):
            self.assertEqual(main([]), 0)
            self.assertEqual(main(['--dry-run']), 0)
        self.assertFalse(settings.chroma_path.exists())
        self.assertFalse(settings.ingest_report_path.exists())

    def test_invalid_args(self):
        for args in (['--limit', '16'], ['--live', '--limit', '0'], ['--dry-run', '--live'], ['--live', '--limit', 'abc']):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                main(args)

    def test_full_dataset_rejected_without_isolated_v3(self):
        with patch('ingest.load_settings', return_value=replace(
            self.settings,
            data_path=self.settings.full_data_path,
            collection_name='iranian_legal_gemini_embedding_001_v3',
            ingest_expected_records=3856,
            chroma_path=self.root / 'not_isolated',
        )), patch('builtins.print'):
            self.assertEqual(main(['--dry-run']), 1)

    def test_pilot_limit_forwarded_and_failure_exit(self):
        settings = self._v3_settings(api_key='offline-placeholder')
        with patch('ingest.load_settings', return_value=settings), patch('ingest.VectorStore'), \
             patch('ingest.Embedder'), patch('ingest.ingest') as runner, patch('builtins.print'):
            runner.return_value = {'status': 'PARTIAL'}
            self.assertEqual(main(['--live', '--limit', '16']), 0)
            self.assertEqual(runner.call_args.kwargs['limit'], 16)
            runner.return_value = {'status': 'FAILED'}
            self.assertEqual(main(['--live']), 1)

    def test_verifier_missing_db_no_creation(self):
        settings = replace(self.settings, data_path=self.source, ingest_expected_records=5)
        with patch('scripts.check_vector_store.load_settings', return_value=settings), patch('builtins.print'):
            self.assertEqual(verify_main([]), 1)
        self.assertFalse(settings.chroma_path.exists())

    def test_verifier_partial_and_complete(self):
        from rag.ingestion import ingest
        settings = replace(self.settings, data_path=self.source, ingest_expected_records=5)
        ingest(settings, self.dataset, self.store, self.embedder, limit=2, progress=lambda _: None)
        with patch('scripts.check_vector_store.load_settings', return_value=settings), patch('builtins.print'):
            self.assertEqual(verify_main([]), 0)
            self.assertEqual(verify_main(['--require-complete']), 1)
            ingest(settings, self.dataset, self.store, self.embedder, progress=lambda _: None)
            self.assertEqual(verify_main(['--require-complete']), 0)
