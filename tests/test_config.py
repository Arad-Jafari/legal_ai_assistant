"""Offline settings validation."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from config import Settings, load_settings, ROOT
from ai.api_client import APIClient


class ConfigTests(unittest.TestCase):
    def load(self, content, environment=None):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / '.env'
            path.write_text(content, encoding='utf-8')
            with patch.dict(os.environ, environment or {}, clear=True):
                return load_settings(path)

    def test_environment_precedence(self):
        self.assertEqual(self.load('APP_NAME=file', {'APP_NAME': 'process'}).app_name, 'process')

    def test_paths(self):
        self.assertEqual(self.load('DATA_PATH=data/demo.jsonl').data_path, ROOT / 'data/demo.jsonl')

    def test_boolean(self):
        self.assertFalse(self.load('DEBUG=false').debug)
        self.assertTrue(self.load('DEBUG=TRUE').debug)
        with self.assertRaises(ValueError):
            self.load('DEBUG=maybe')

    def test_bad_numbers(self):
        for value in ('EMBEDDING_BATCH_SIZE=0', 'EMBEDDING_DIMENSIONS=32',
                      'API_TIMEOUT_SECONDS=nan', 'API_MAX_RETRIES=-1',
                      'API_MAX_RETRIES=6', 'EMBEDDING_TEST_MAX_TEXTS=21',
                      'EMBEDDING_BATCH_SIZE=secret-invalid'):
            with self.subTest(value=value), self.assertRaises(ValueError) as raised:
                self.load(value)
            self.assertNotIn('secret-invalid', str(raised.exception))

    def test_missing_credentials_offline(self):
        settings = self.load('')
        api = APIClient(settings)
        self.assertIsNone(api._client)
        with self.assertRaises(ValueError):
            _ = api.client

    def test_secret_repr(self):
        self.assertNotIn('sentinel-secret', repr(Settings(api_key='sentinel-secret')))

    def test_endpoint_and_models(self):
        for content in ('OPENAI_BASE_URL=https://openrouter.ai/api/v1',
                        'GAPGPT_BASE_URL=https://openrouter.ai/api/v1',
                        'OPENAI_BASE_URL=https://other.example/api/v1',
                        'LLM_MODEL=other', 'EMBEDDING_MODEL=', 'AI_PROVIDER=other',
                        'AI_PROVIDER=openrouter'):
            with self.subTest(content=content), self.assertRaises(ValueError):
                self.load(content)

    def test_gapgpt_defaults(self):
        settings = self.load('')
        self.assertEqual(settings.provider, 'gapgpt')
        self.assertEqual(settings.base_url, 'https://api.gapgpt.ir/v1')
        self.assertEqual(settings.llm_model, 'qwen3.6-35b-a3b')
        self.assertEqual(settings.embedding_model, 'gemini-embedding-001')
        self.assertEqual(settings.dimensions, 3072)
        self.assertEqual(settings.collection_name, 'iranian_legal_gemini_embedding_001_v3')
        self.assertEqual(settings.knowledge_version, 'v3')
        self.assertEqual(settings.llm_max_output_tokens, 4096)
        self.assertEqual(settings.llm_max_retries, 0)
        self.assertFalse(settings.embedding_query_instruction_enabled)

    def test_legacy_llm_retry_setting_defaults_to_zero_and_validates_overrides(self):
        self.assertEqual(self.load('').llm_max_retries, 0)
        self.assertEqual(self.load('LLM_MAX_RETRIES=2').llm_max_retries, 2)

    def test_llm_max_output_tokens_bounds(self):
        self.assertEqual(self.load('LLM_MAX_OUTPUT_TOKENS=4096').llm_max_output_tokens, 4096)
        for content in ('LLM_MAX_OUTPUT_TOKENS=0', 'LLM_MAX_OUTPUT_TOKENS=8193'):
            with self.subTest(content=content), self.assertRaises(ValueError):
                self.load(content)

    def test_retrieval_settings(self):
        settings = self.load('RETRIEVAL_TOP_K=3\nRETRIEVAL_CANDIDATE_K=10\nRETRIEVAL_MIN_SIMILARITY=')
        self.assertEqual(settings.retrieval_top_k, 3)
        self.assertEqual(settings.retrieval_candidate_k, 10)
        self.assertIsNone(settings.retrieval_min_similarity)
        settings = self.load('RETRIEVAL_MIN_SIMILARITY=0.55')
        self.assertAlmostEqual(settings.retrieval_min_similarity, 0.55)
        for content in ('RETRIEVAL_TOP_K=0', 'RETRIEVAL_CANDIDATE_K=2\nRETRIEVAL_TOP_K=5',
                        'RETRIEVAL_MIN_SIMILARITY=2', 'RETRIEVAL_EVAL_MAX_QUERIES=41'):
            with self.subTest(content=content), self.assertRaises(ValueError):
                self.load(content)

    def test_llm_settings(self):
        settings = self.load('LLM_TEMPERATURE=0.1\nLLM_MAX_OUTPUT_TOKENS=800\nLLM_REQUIRE_CITATIONS=true')
        self.assertAlmostEqual(settings.llm_temperature, 0.1)
        self.assertEqual(settings.llm_max_output_tokens, 800)
        self.assertTrue(settings.llm_require_citations)
        self.assertIsNone(settings.retrieval_min_similarity)
        for content in ('LLM_TEMPERATURE=3', 'LLM_TOP_P=0', 'LLM_MAX_OUTPUT_TOKENS=0',
                        'LLM_MAX_RETRIES=9', 'LLM_SMOKE_MAX_REQUESTS=0'):
            with self.subTest(content=content), self.assertRaises(ValueError):
                self.load(content)
