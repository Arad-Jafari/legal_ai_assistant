"""Mocked embedding tests; network access is forbidden."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch
from config import Settings, QUERY_INSTRUCTION
from rag.embedder import Embedder, models_match
from ai.api_client import ProviderError

MODEL = 'gemini-embedding-001'
DIMS = 3072


def response(indexes=(0,), vectors=None, usage=True, model=MODEL):
    vectors = vectors if vectors is not None else [[float(i + 1)] * DIMS for i in indexes]
    return NS(data=[NS(index=i, embedding=v) for i, v in zip(indexes, vectors)],
              model=model,
              usage=NS(prompt_tokens=5, total_tokens=5) if usage else None)


class EmbeddingTests(unittest.TestCase):
    def setUp(self):
        self.network = patch('socket.socket.connect', side_effect=AssertionError('Network forbidden'))
        self.network.start()
        self.addCleanup(self.network.stop)
        self.settings = Settings(api_key='', batch_size=2)
        self.api = Mock()
        self.engine = Embedder(self.settings, self.api)

    def test_single_document(self):
        self.api.embeddings.return_value = response()
        self.assertEqual(len(self.engine.embed_document('متن فارسی')), DIMS)
        self.api.embeddings.assert_called_once_with(['متن فارسی'])

    def test_query_uses_raw_text_by_default(self):
        self.api.embeddings.return_value = response()
        self.engine.embed_query('پرسش')
        self.api.embeddings.assert_called_once_with(['پرسش'])

    def test_query_instruction_when_enabled(self):
        settings = Settings(api_key='', batch_size=2, embedding_query_instruction_enabled=True)
        engine = Embedder(settings, self.api)
        self.api.embeddings.return_value = response()
        engine.embed_query('پرسش')
        self.api.embeddings.assert_called_once_with([f'Instruct: {QUERY_INSTRUCTION}\nQuery: پرسش'])

    def test_batch_splitting_and_order(self):
        self.api.embeddings.side_effect = [response((1, 0)), response((0,))]
        vectors = self.engine.embed_documents(['a', 'b', 'c'])
        self.assertEqual([v[0] for v in vectors], [1, 2, 1])
        self.assertEqual([call.args[0] for call in self.api.embeddings.call_args_list], [['a', 'b'], ['c']])

    def test_empty(self):
        self.assertEqual(self.engine.embed_documents([]), [])
        self.api.embeddings.assert_not_called()

    def test_invalid_input_before_request(self):
        for inputs in (['valid', ' '], ['a', None], 'abc', [3]):
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                self.engine.embed_documents(inputs)
        self.api.embeddings.assert_not_called()

    def test_invalid_vectors(self):
        for vector in ([1], [0] * DIMS, [float('nan')] * DIMS,
                       [float('inf')] * DIMS, ['x'] * DIMS):
            self.api.embeddings.return_value = response(vectors=[vector])
            with self.subTest(first=vector[0]), self.assertRaises(ProviderError):
                self.engine.embed_document('text')
            self.assertFalse(self.engine.usage[-1]['success'])

    def test_bad_indexes_and_counts(self):
        for indexes in ((0, 0), (0,), (0, 2), (-1, 0), (False, True)):
            self.api.embeddings.return_value = response(indexes)
            with self.subTest(indexes=indexes), self.assertRaises(ProviderError) as raised:
                self.engine.embed_documents(['a', 'b'])
            message = str(raised.exception)
            self.assertTrue('Invalid response indexes' in message or 'Incorrect response count' in message)

    def test_exact_model_identifier_match(self):
        self.api.embeddings.return_value = response(model=MODEL)
        self.assertEqual(len(self.engine.embed_document('a')), DIMS)
        self.assertEqual(self.engine.usage[0]['requested_model'], MODEL)
        self.assertEqual(self.engine.usage[0]['returned_model'], MODEL)
        self.assertTrue(self.engine.usage[0]['success'])

    def test_model_identifier_case_insensitive_match(self):
        self.assertTrue(models_match(MODEL, 'Gemini-Embedding-001'))
        self.api.embeddings.return_value = response(model='Gemini-Embedding-001')
        vectors = self.engine.embed_document('a')
        self.assertEqual(len(vectors), DIMS)
        entry = self.engine.usage[0]
        self.assertEqual(entry['requested_model'], MODEL)
        self.assertEqual(entry['returned_model'], 'Gemini-Embedding-001')
        self.assertTrue(entry['success'])

    def test_wrong_returned_model(self):
        self.assertFalse(models_match(MODEL, 'text-embedding-3-large'))
        result = response(model='other/unrelated-model')
        self.api.embeddings.return_value = result
        with self.assertRaisesRegex(ProviderError, 'Model identifier mismatch'):
            self.engine.embed_document('a')
        entry = self.engine.usage[0]
        self.assertEqual(entry['returned_model'], 'other/unrelated-model')
        self.assertFalse(entry['success'])
        self.assertEqual(entry['prompt_tokens'], 5)
        self.assertEqual(entry['total_tokens'], 5)

    def test_valid_vectors_with_capitalized_model(self):
        self.api.embeddings.return_value = response(
            model='Gemini-Embedding-001',
            vectors=[[float(i + 1) for i in range(DIMS)]],
        )
        vectors = self.engine.embed_document('a')
        self.assertEqual(len(vectors), DIMS)
        self.assertEqual(self.engine.usage[0]['dimensions'], DIMS)

    def test_dimension_mismatch_still_rejected(self):
        self.api.embeddings.return_value = response(
            model=MODEL, vectors=[[1.0] * 8],
        )
        with self.assertRaisesRegex(ProviderError, 'Embedding dimension mismatch'):
            self.engine.embed_document('a')

    def test_missing_vectors_diagnostic(self):
        self.api.embeddings.return_value = NS(model=MODEL, data=None,
                                              usage=NS(prompt_tokens=1, total_tokens=1))
        with self.assertRaisesRegex(ProviderError, 'Missing response vectors'):
            self.engine.embed_document('a')
        self.assertEqual(self.engine.usage[0]['prompt_tokens'], 1)

    def test_usage(self):
        self.api.embeddings.return_value = response()
        self.engine.embed_document('a')
        entry = self.engine.usage[0]
        self.assertEqual(entry['prompt_tokens'], 5)
        self.assertEqual(entry['returned_vectors'], 1)
        self.assertEqual(entry['request_count'], 1)
        self.assertGreaterEqual(entry['duration_seconds'], 0)
        self.assertTrue(entry['success'])

    def test_missing_usage(self):
        self.api.embeddings.return_value = response(usage=False)
        self.engine.embed_document('a')
        self.assertIsNone(self.engine.usage[0]['total_tokens'])

    def test_partial_failure(self):
        self.api.embeddings.side_effect = [response((0, 1)), ProviderError('failure')]
        with self.assertRaisesRegex(ProviderError, 'after 2 successful inputs'):
            self.engine.embed_documents(['a', 'b', 'c'])
        self.assertEqual([entry['success'] for entry in self.engine.usage], [True, False])
