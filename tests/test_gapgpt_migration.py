"""GapGPT migration regressions: provider isolation, V3 contract, OpenRouter absence."""
from __future__ import annotations

import inspect
import unittest
from pathlib import Path
from unittest.mock import Mock

from config import ROOT, Settings, load_settings
from ai.api_client import APIClient, ProviderError
from rag.knowledge_base import (
    ACTIVE_COLLECTION,
    ACTIVE_DIMENSIONS,
    ACTIVE_EMBEDDING_MODEL,
    ACTIVE_PROVIDER,
    ACTIVE_VERSION,
    V2_COLLECTION,
    VERSION_CONTRACTS,
)
from rag.manifest import build_manifest


class GapGPTMigrationTests(unittest.TestCase):
    def test_active_contract_is_v3_gapgpt(self):
        self.assertEqual(ACTIVE_VERSION, 'v3')
        self.assertEqual(ACTIVE_PROVIDER, 'gapgpt')
        self.assertEqual(ACTIVE_COLLECTION, 'iranian_legal_gemini_embedding_001_v3')
        self.assertEqual(ACTIVE_EMBEDDING_MODEL, 'gemini-embedding-001')
        self.assertEqual(ACTIVE_DIMENSIONS, 3072)
        self.assertEqual(VERSION_CONTRACTS['v2']['collection'], V2_COLLECTION)
        self.assertEqual(VERSION_CONTRACTS['v3']['provider'], 'gapgpt')

    def test_api_client_source_has_no_openrouter(self):
        source = Path(inspect.getsourcefile(APIClient)).read_text(encoding='utf-8')
        self.assertNotIn('openrouter', source.casefold())
        self.assertIn('gapgpt', source.casefold())

    def test_config_source_rejects_openrouter_path(self):
        source = (ROOT / 'config.py').read_text(encoding='utf-8')
        self.assertIn('gapgpt', source.casefold())
        self.assertNotIn('openrouter.ai', source.casefold())

    def test_compose_points_at_gapgpt_v3(self):
        compose = (ROOT / 'docker-compose.yml').read_text(encoding='utf-8')
        self.assertIn('AI_PROVIDER: gapgpt', compose)
        self.assertIn('iranian_legal_gemini_embedding_001_v3', compose)
        self.assertIn('gemini-embedding-001', compose)
        self.assertIn('qwen3.6-35b-a3b', compose)
        self.assertIn('knowledge_seed/v3', compose)
        self.assertNotIn('openrouter.ai', compose)

    def test_manifest_records_gapgpt_provider(self):
        settings = Settings(api_key='')
        dataset = type('D', (), {
            'path': settings.data_path,
            'checksum': 'a' * 64,
            'records': [None] * settings.ingest_expected_records,
        })()
        manifest = build_manifest(settings, dataset)
        self.assertEqual(manifest['provider'], 'gapgpt')
        self.assertEqual(manifest['knowledge_version'], 'v3')
        self.assertEqual(manifest['dimensions'], 3072)
        self.assertFalse(manifest['embedding_query_instruction_enabled'])

    def test_rate_limit_sanitized(self):
        import httpx
        from openai import APIStatusError
        request = httpx.Request('POST', 'https://api.gapgpt.ir/v1/chat/completions')
        error = APIStatusError('secret-rate', response=httpx.Response(429, request=request), body=None)
        sdk = Mock()
        sdk.chat.completions.create.side_effect = error
        with self.assertRaises(ProviderError) as raised:
            APIClient(Settings(api_key=''), sdk).chat_completions(
                [{'role': 'user', 'content': 'x'}], temperature=0.2, top_p=1.0, max_tokens=8)
        self.assertEqual(str(raised.exception), 'Provider rate limit reached')
        self.assertNotIn('secret-rate', str(raised.exception))
