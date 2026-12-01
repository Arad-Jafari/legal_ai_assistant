"""Real temporary ChromaDB integration, including independent process reopen."""
from dataclasses import replace
import json
import subprocess
import sys
import unittest
from unittest.mock import patch
from tests.phase3_helpers import DatabaseFixture, vector
from rag.dataset_loader import adapt_metadata
from rag.vector_store import VectorStore, StoreError


class StoreTests(DatabaseFixture, unittest.TestCase):
    def insert(self):
        self.store.initialize()
        rows = self.rows[:2]
        self.store.upsert_records([r['id'] for r in rows], [r['text'] for r in rows],
                                  [vector(0), vector(1)],
                                  [adapt_metadata(r, self.dataset, 1) for r in rows])

    def test_persistence_roundtrip_and_query(self):
        self.assertFalse(self.settings.chroma_path.exists())
        self.insert()
        reopened = VectorStore(self.settings, self.store.manifest).initialize(create=False)
        self.assertEqual(reopened.count(), 2)
        row = reopened.get_records(['0'])['0']
        self.assertEqual(row['document'], self.rows[0]['text'])
        self.assertEqual(json.loads(row['metadata']['_ingest_original_metadata']), self.rows[0]['metadata'])
        self.assertEqual(reopened.collection.configuration['hnsw']['space'], 'cosine')
        self.assertIsNone(reopened.collection.configuration['embedding_function'])
        result = reopened.collection.query(query_embeddings=[vector(0)], n_results=2,
                                           include=['metadatas', 'distances'])
        self.assertEqual(result['ids'][0], ['0', '1'])
        self.assertAlmostEqual(result['distances'][0][0], 0, places=5)
        self.assertAlmostEqual(result['distances'][0][1], 1, places=5)
        self.assertEqual(result['metadatas'][0][0]['legal_status'], 'unverified')
        with self.assertRaises(ValueError):
            reopened.collection.add(ids=['no-auto'], documents=['no automatic embedding'])

    def test_independent_process_persistence(self):
        # Writer and reader are separate child processes; writer exits first.
        code = """
import sys, chromadb
from chromadb.config import Settings
client=chromadb.PersistentClient(path=sys.argv[1],settings=Settings(anonymized_telemetry=False))
if sys.argv[2]=='write':
 c=client.create_collection('restart-test',embedding_function=None,configuration={'hnsw':{'space':'cosine'}})
 c.add(ids=['saved'],documents=['original'],embeddings=[[1.,0.]],metadatas=[{'legal_status':'unverified'}])
else:
 c=client.get_collection('restart-test',embedding_function=None)
 r=c.get(ids=['saved'],include=['documents','metadatas','embeddings'])
 assert c.count()==1 and r['documents']==['original'] and len(r['embeddings'][0])==2
 assert r['metadatas'][0]['legal_status']=='unverified'
 print('PERSISTENCE PASS')
"""
        for mode in ('write', 'read'):
            result = subprocess.run([sys.executable, '-c', code, str(self.root / 'restart'), mode],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('PERSISTENCE PASS', result.stdout)

    def test_no_create_when_missing(self):
        with self.assertRaises(StoreError):
            self.store.initialize(create=False)
        self.assertFalse(self.settings.chroma_path.exists())

    def test_compatibility_conflicts(self):
        self.insert()
        for key in ('embedding_model', 'dimensions', 'dataset_sha256', 'document_configuration', 'schema_version'):
            wrong = dict(self.store.manifest, **{key: 'incompatible'})
            with self.subTest(key=key), self.assertRaises(StoreError):
                VectorStore(self.settings, wrong).initialize()
        with self.assertWarns(UserWarning):
            VectorStore(self.settings, dict(self.store.manifest, query_instruction_hash='changed')).initialize()
        self.store.collection.modify(configuration={'hnsw': {'ef_search': 50}})
        self.assertEqual(self.store.count(), 2)

    def test_wrong_actual_metric(self):
        import chromadb
        from chromadb.config import Settings
        from rag.dataset_loader import canonical
        client = chromadb.PersistentClient(path=str(self.settings.chroma_path), settings=Settings(anonymized_telemetry=False))
        client.create_collection(self.settings.collection_name, embedding_function=None,
                                 metadata={'_ingest_manifest': canonical(self.store.manifest)},
                                 configuration={'hnsw': {'space': 'l2'}})
        with self.assertRaises(StoreError):
            self.store.initialize()

    def test_vector_and_overwrite_rejection(self):
        self.insert()
        metadata = adapt_metadata(self.rows[0], self.dataset, 1)
        for value in ([1], [0.] * 4096, [float('nan')] * 4096):
            with self.subTest(first=value[0]), self.assertRaises(ValueError):
                self.store.upsert_records(['new'], ['text'], [value], [metadata])
        with self.assertRaises(StoreError):
            self.store.upsert_records(['0'], ['changed'], [vector()], [metadata])

    def test_query_by_vector_and_filters(self):
        self.insert()
        hits = self.store.query_by_vector(vector(0), top_k=2)
        self.assertEqual(hits[0]['id'], '0')
        self.assertAlmostEqual(hits[0]['distance'], 0.0, places=5)
        filtered = self.store.query_by_vector(vector(0), top_k=2, where={'legal_status': 'unverified'})
        self.assertEqual(len(filtered), 2)
        empty = self.store.query_by_vector(vector(0), top_k=2, where={'legal_status': 'verified'})
        self.assertEqual(empty, [])
        with self.assertRaises(ValueError):
            self.store.query_by_vector([1.0], top_k=1)
