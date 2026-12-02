"""Offline Persian query normalization tests."""
import unittest
from config import QUERY_INSTRUCTION, Settings
from rag.embedder import Embedder
from rag.query_processor import normalize_persian_text, process_query
from unittest.mock import Mock
from types import SimpleNamespace as NS


class QueryProcessorTests(unittest.TestCase):
    def test_valid_persian_and_preservation(self):
        original = 'قرارداد خصوصی تحت چه شرایطی اعتبار قانونی ندارد؟'
        processed = process_query(original, 4000)
        self.assertEqual(processed.original, original)
        self.assertIn('ندارد', processed.normalized)
        self.assertIn('قرارداد', processed.normalized)

    def test_arabic_persian_chars_and_digits(self):
        self.assertEqual(normalize_persian_text('قانون مدني ماده ۱۰'), 'قانون مدنی ماده 10')
        self.assertEqual(normalize_persian_text('ماده ١٢٣ و ۱۲۳'), 'ماده 123 و 123')
        self.assertEqual(normalize_persian_text('كسب و كار'), 'کسب و کار')

    def test_whitespace_and_format_marks(self):
        self.assertEqual(normalize_persian_text('  ماده\u200f  10  '), 'ماده 10')
        # ZWNJ is preserved by normalize_persian_text.
        self.assertIn('\u200c', normalize_persian_text('مالیات‌های'))

    def test_invalid_inputs(self):
        for value in ('', '   ', None, 3):
            with self.subTest(value=value), self.assertRaises(ValueError):
                process_query(value, 4000)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            process_query('x' * 11, 10)

    def test_raw_query_embedding_by_default(self):
        settings = Settings(api_key='')
        api = Mock()
        api.embeddings.return_value = NS(
            data=[NS(index=0, embedding=[1.0] + [0.0] * 3071)],
            model=settings.embedding_model,
            usage=NS(prompt_tokens=1, total_tokens=1),
        )
        Embedder(settings, api).embed_query(process_query('پرسش', 100).normalized)
        sent = api.embeddings.call_args.args[0][0]
        self.assertEqual(sent, 'پرسش')
        self.assertNotIn('Instruct:', sent)

    def test_instruction_applied_when_enabled(self):
        settings = Settings(api_key='', embedding_query_instruction_enabled=True)
        api = Mock()
        api.embeddings.return_value = NS(
            data=[NS(index=0, embedding=[1.0] + [0.0] * 3071)],
            model=settings.embedding_model,
            usage=NS(prompt_tokens=1, total_tokens=1),
        )
        Embedder(settings, api).embed_query(process_query('پرسش', 100).normalized)
        sent = api.embeddings.call_args.args[0][0]
        self.assertEqual(sent.count('Instruct:'), 1)
        self.assertTrue(sent.startswith(f'Instruct: {QUERY_INSTRUCTION}\nQuery: '))
