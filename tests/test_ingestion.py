"""Real-database idempotency, interruption, conflicts, and locking tests."""
import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from tests.phase3_helpers import DatabaseFixture, vector
from rag.dataset_loader import adapt_metadata
from rag.embedder import Embedder
from rag.ingestion import ingest, verify_records, writer_lock
from rag.vector_store import StoreError


class IngestionTests(DatabaseFixture, unittest.TestCase):
    def run_ingest(self, **kwargs):
        return ingest(self.settings, self.dataset, self.store, self.embedder, progress=lambda _: None, **kwargs)

    def test_success_and_repeat(self):
        report = self.run_ingest()
        self.assertEqual(report['status'], 'COMPLETED')
        self.assertEqual(report['newly_persisted'], 5)
        self.assertEqual(report['logical_api_requests'], 3)
        self.assertFalse(report['usage_complete'])
        self.assertEqual([len(c.args[0]) for c in self.embedder.embed_documents.call_args_list], [2, 2, 1])
        for i in range(5):
            self.assertAlmostEqual(self.store.get_records([str(i)])[str(i)]['embedding'][i], 1)
        self.embedder.embed_documents.reset_mock()
        report = self.run_ingest()
        self.assertEqual(report['skipped_records'], 5)
        self.assertEqual(report['newly_embedded'], 0)
        self.assertEqual(report['logical_api_requests'], 0)
        self.embedder.embed_documents.assert_not_called()
        self.assertEqual(json.loads(self.settings.ingest_report_path.read_text())['status'], 'COMPLETED')

    def test_pilot_resume(self):
        first = self.run_ingest(limit=2)
        self.assertEqual(first['status'], 'PARTIAL')
        self.assertEqual(first['remaining_records'], 3)
        second = self.run_ingest()
        self.assertEqual(second['status'], 'COMPLETED')
        self.assertEqual(second['existing_records'], 2)
        self.assertEqual(second['newly_embedded'], 3)

    def test_api_failure_then_resume(self):
        original = self.embedder.embed_documents.side_effect
        calls = 0
        def fail_second(texts):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError('private raw failure')
            return original(texts)
        self.embedder.embed_documents.side_effect = fail_second
        report = self.run_ingest()
        self.assertEqual(report['status'], 'FAILED')
        self.assertEqual(report['newly_persisted'], 2)
        self.assertNotIn('private raw failure', self.settings.ingest_report_path.read_text())
        self.embedder.embed_documents.side_effect = original
        self.assertEqual(self.run_ingest()['newly_embedded'], 3)

    def test_database_failure_after_write(self):
        original = self.store.upsert_records
        def write_then_fail(*args):
            original(*args)
            raise RuntimeError('uncertain acknowledgement')
        with patch.object(self.store, 'upsert_records', side_effect=write_then_fail):
            report = self.run_ingest()
        self.assertEqual(report['newly_persisted'], 2)
        self.assertEqual(report['status'], 'FAILED')
        self.assertEqual(self.run_ingest()['newly_embedded'], 3)

    def test_database_failure_before_write(self):
        with patch.object(self.store, 'upsert_records', side_effect=StoreError('write failed')):
            report = self.run_ingest()
        self.assertEqual(report['newly_embedded'], 2)
        self.assertEqual(report['newly_persisted'], 0)
        self.assertEqual(report['remaining_records'], 5)
        self.assertEqual(self.run_ingest()['newly_embedded'], 5)

    def test_conflicting_record_and_unexpected_id(self):
        self.store.initialize()
        metadata = adapt_metadata(self.rows[0], self.dataset, 1)
        self.store.collection.add(ids=['0'], documents=['tampered'], embeddings=[vector()], metadatas=[metadata])
        report = self.run_ingest()
        self.assertEqual(report['status'], 'FAILED')
        self.embedder.embed_documents.assert_not_called()

    def test_single_writer(self):
        with writer_lock(self.settings.chroma_path / '.ingest.lock'):
            with self.assertRaises(StoreError):
                self.run_ingest()

    def test_bad_batch_not_written(self):
        self.embedder.embed_documents.side_effect = None
        self.embedder.embed_documents.return_value = [vector()]
        report = self.run_ingest()
        self.assertEqual(report['status'], 'FAILED')
        self.assertEqual(self.store.count(), 0)

    def test_interrupted_recovery(self):
        original = self.embedder.embed_documents.side_effect
        calls = 0
        def interrupt(texts):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise KeyboardInterrupt()
            return original(texts)
        self.embedder.embed_documents.side_effect = interrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_ingest()
        self.embedder.embed_documents.side_effect = original
        self.assertEqual(self.run_ingest()['newly_embedded'], 3)

    def test_dataset_version_conflict(self):
        from rag.dataset_loader import load_dataset
        from rag.manifest import build_manifest
        from rag.vector_store import VectorStore
        self.run_ingest(limit=2)
        self.source.write_bytes(self.source.read_bytes() + b'\n')
        changed = load_dataset(self.source, 5)
        store = VectorStore(self.settings, build_manifest(self.settings, changed))
        self.embedder.embed_documents.reset_mock()
        report = ingest(self.settings, changed, store, self.embedder, progress=lambda _: None)
        self.assertEqual(report['status'], 'FAILED')
        self.embedder.embed_documents.assert_not_called()

    def test_unexpected_record_rejected(self):
        self.store.initialize()
        self.store.collection.add(ids=['unexpected'], documents=['text'], embeddings=[vector()],
                                  metadatas=[{'legal_status': 'unverified'}])
        self.assertEqual(self.run_ingest()['status'], 'FAILED')
        self.embedder.embed_documents.assert_not_called()

    def test_provider_error_message_preserved(self):
        from ai.api_client import ProviderError
        self.embedder.embed_documents.side_effect = ProviderError(
            "Model identifier mismatch: requested 'qwen/qwen3-embedding-8b', "
            "returned 'other/model'"
        )
        report = self.run_ingest()
        self.assertEqual(report['status'], 'FAILED')
        self.assertIn('Model identifier mismatch', report['error'])
        self.assertIsNone(report['available_prompt_tokens'])
        self.assertIsNone(report['available_total_tokens'])

    def test_ingestion_accepts_capitalized_returned_model(self):
        api = Mock()

        def fake_embeddings(texts):
            return NS(
                model='Qwen/Qwen3-Embedding-8B',
                data=[NS(index=i, embedding=vector(i)) for i in range(len(texts))],
                usage=NS(prompt_tokens=3, total_tokens=3),
            )

        api.embeddings.side_effect = fake_embeddings
        embedder = Embedder(self.settings, api)
        report = ingest(self.settings, self.dataset, self.store, embedder, progress=lambda _: None)
        self.assertEqual(report['status'], 'COMPLETED')
        self.assertEqual(report['newly_persisted'], 5)
        self.assertTrue(all(entry['returned_model'] == 'Qwen/Qwen3-Embedding-8B' for entry in report['usage']))
        self.assertTrue(all(entry['requested_model'] == 'qwen/qwen3-embedding-8b' for entry in report['usage']))
        self.assertEqual(report['available_total_tokens'], 9)
        self.assertEqual(self.settings.embedding_model, 'qwen/qwen3-embedding-8b')

