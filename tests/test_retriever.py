"""Retriever integration tests with temporary Chroma collections."""
from dataclasses import replace
import json
import unittest
from unittest.mock import Mock
from config import Settings
from rag.dataset_loader import adapt_metadata, load_dataset
from rag.embedder import Embedder
from rag.legal_reference import ExactReferenceIndex
from rag.manifest import build_manifest
from rag.retrieval_types import RetrievalAuthorizationError, RetrievalFilters, RetrievalRequest
from rag.retriever import LegalRetriever, cosine_similarity_from_distance
from rag.vector_store import VectorStore
from tests.phase3_helpers import DatabaseFixture, vector


class RetrieverTests(DatabaseFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        # Richer fixture with repeated article numbers across instruments.
        self.rows = [
            dict(id='civil-10', text='قانون مدنی ماده 10 قراردادهای خصوصی',
                 metadata=dict(law_name='قانون مدنی', instrument_label='قانون مدنی', category='civil',
                               article_number='10', article_label='ماده 10', legal_status='unverified',
                               requires_review=True, source_file='civil.pdf', page_start=1, page_end=1,
                               record_kind='provision', part=1, parts=1)),
            dict(id='tax-1', text='قانون مالیات‌های مستقیم ماده 1 اشخاص مشمول',
                 metadata=dict(law_name='قانون مالیات‌های مستقیم', instrument_label='قانون مالیات‌های مستقیم',
                               category='tax', article_number='1', article_label='ماده 1',
                               legal_status='unverified', requires_review=True, source_file='tax.pdf',
                               page_start=1, page_end=1, record_kind='provision', part=1, parts=1)),
            dict(id='commerce-1a', text='قانون تجارت ماده 1 تاجر',
                 metadata=dict(law_name='قانون تجارت', instrument_label='قانون تجارت', category='commerce',
                               article_number='1', article_label='ماده 1', legal_status='unverified',
                               requires_review=True, source_file='com.pdf', page_start=1, page_end=1,
                               record_kind='provision', part=1, parts=1)),
            dict(id='commerce-1b', text='لایحه اصلاح قانون تجارت ماده 1 شرکت سهامی',
                 metadata=dict(law_name='قانون تجارت',
                               instrument_label='لایحه قانونی اصلاح قسمتی از قانون تجارت (بخش الحاقی 1347)',
                               category='commerce', article_number='1', article_label='ماده 1',
                               legal_status='unverified', requires_review=True, source_file='com.pdf',
                               page_start=2, page_end=2, record_kind='provision', part=1, parts=1)),
            dict(id='const-22', text='قانون اساسی اصل بیست و دوم حیثیت جان مال',
                 metadata=dict(law_name='قانون اساسی جمهوری اسلامی ایران',
                               instrument_label='قانون اساسی جمهوری اسلامی ایران', category='constitution',
                               article_number='22', article_label='اصل بیست و دوم', legal_status='unverified',
                               requires_review=True, source_file='const.pdf', page_start=3, page_end=3,
                               record_kind='provision', part=1, parts=1)),
        ]
        self.source.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in self.rows), encoding='utf-8')
        self.settings = replace(self.settings, retrieval_candidate_k=4, retrieval_top_k=3, retrieval_max_top_k=10)
        self.dataset = load_dataset(self.source, 5)
        self.store = VectorStore(self.settings, build_manifest(self.settings, self.dataset))
        self.store.initialize()
        embeddings = [vector(i) for i in range(5)]
        self.store.upsert_records(
            [r['id'] for r in self.rows], [r['text'] for r in self.rows], embeddings,
            [adapt_metadata(r, self.dataset, 1) for r in self.rows],
        )
        self.api = Mock()
        self.embedder = Embedder(self.settings, self.api)
        self.retriever = LegalRetriever(self.settings, self.store, self.embedder)

    def _mock_query_vector(self, index=0):
        self.api.embeddings.return_value = type('R', (), {
            'data': [type('D', (), {'index': 0, 'embedding': vector(index)})()],
            'model': self.settings.embedding_model,
            'usage': type('U', (), {'prompt_tokens': 2, 'total_tokens': 2})(),
        })()

    def test_cosine_distance_conversion(self):
        self.assertAlmostEqual(cosine_similarity_from_distance(0.0), 1.0)
        self.assertAlmostEqual(cosine_similarity_from_distance(1.0), 0.0)

    def test_exact_lookup_no_embedding(self):
        response = self.retriever.retrieve(RetrievalRequest(
            query='ماده ۱۰ قانون مدنی', mode='exact', allow_embeddings=False,
        ))
        self.api.embeddings.assert_not_called()
        self.assertEqual(response.usage['logical_api_requests'], 0)
        self.assertEqual(response.passages[0].record_id, 'civil-10')
        self.assertIsNone(response.passages[0].similarity)
        self.assertEqual(response.exact_lookup_status, 'exact')

    def test_ambiguous_article(self):
        response = self.retriever.retrieve(RetrievalRequest(query='ماده ۱', mode='exact'))
        self.assertEqual(response.evidence_status, 'AMBIGUOUS_REFERENCE')
        self.assertGreaterEqual(len(response.passages), 2)
        self.assertTrue(any(ref.ambiguous for ref in response.ambiguous_references))

    def test_missing_article(self):
        response = self.retriever.retrieve(RetrievalRequest(query='ماده ۹۹۹۹ قانون مدنی', mode='exact'))
        self.assertEqual(response.returned_count, 0)
        self.assertEqual(response.evidence_status, 'NO_RESULTS')

    def test_semantic_retrieval_and_authorization(self):
        with self.assertRaises(RetrievalAuthorizationError):
            self.retriever.retrieve(RetrievalRequest(query='قرارداد خصوصی', mode='semantic'))
        self._mock_query_vector(0)
        response = self.retriever.retrieve(RetrievalRequest(
            query='قرارداد خصوصی', mode='semantic', allow_embeddings=True, top_k=2, candidate_k=4,
        ))
        self.api.embeddings.assert_called_once()
        self.assertEqual(response.usage['logical_api_requests'], 1)
        self.assertEqual(response.returned_count, 2)
        self.assertEqual(response.passages[0].record_id, 'civil-10')
        self.assertAlmostEqual(response.passages[0].similarity, 1.0, places=5)
        self.assertEqual(response.evidence_status, 'CANDIDATE_EVIDENCE_AVAILABLE')

    def test_filters_and_threshold(self):
        self._mock_query_vector(1)
        response = self.retriever.retrieve(RetrievalRequest(
            query='اشخاص مشمول مالیات', mode='semantic', allow_embeddings=True,
            filters=RetrievalFilters(category='tax'), top_k=3, candidate_k=4,
        ))
        self.assertTrue(all(p.metadata['category'] == 'tax' for p in response.passages))
        self._mock_query_vector(0)
        filtered = self.retriever.retrieve(RetrievalRequest(
            query='قرارداد', mode='semantic', allow_embeddings=True, min_similarity=0.99, top_k=3, candidate_k=4,
        ))
        self.assertTrue(all(p.similarity is None or p.similarity >= 0.99 for p in filtered.passages))

    def test_constitution_exact(self):
        response = self.retriever.retrieve(RetrievalRequest(query='اصل ۲۲ قانون اساسی', mode='exact'))
        self.assertEqual(response.passages[0].record_id, 'const-22')

    def test_dedup_and_combined(self):
        self._mock_query_vector(0)
        response = self.retriever.retrieve(RetrievalRequest(
            query='ماده ۱۰ قانون مدنی درباره قرارداد خصوصی چه می‌گوید؟',
            mode='auto', allow_embeddings=True, top_k=3, candidate_k=4,
        ))
        ids = [p.record_id for p in response.passages]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids[0], 'civil-10')
        self.assertIn(response.passages[0].match_type, {'exact', 'exact+semantic'})

    def test_query_vector_reused_once(self):
        self._mock_query_vector(0)
        self.retriever.retrieve(RetrievalRequest(
            query='قرارداد خصوصی', mode='semantic', allow_embeddings=True, candidate_k=4, top_k=2,
        ))
        self.assertEqual(self.api.embeddings.call_count, 1)
