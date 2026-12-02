"""Transport, error sanitization and GapGPT catalog tests with no real credentials."""
import httpx
import unittest
from unittest.mock import Mock, patch
from openai import APIStatusError, APIConnectionError, APITimeoutError
from config import Settings, LLM_MODEL_ID, EMBEDDING_MODEL_ID
from ai.api_client import APIClient, ProviderError


class ClientTests(unittest.TestCase):
    def test_lazy_reuse_and_retries(self):
        settings = Settings(api_key='fake-test-only')
        with patch('ai.api_client.OpenAI') as factory:
            api = APIClient(settings)
            factory.assert_not_called()
            self.assertIs(api.client, api.client)
            factory.assert_called_once_with(api_key=settings.api_key, base_url=settings.base_url,
                                            timeout=60.0, max_retries=3, http_client=unittest.mock.ANY)

    def test_rejects_non_gapgpt_provider(self):
        with self.assertRaises(ValueError):
            Settings(api_key='', provider='openrouter')

    def test_provider_errors(self):
        request = httpx.Request('POST', 'https://api.gapgpt.ir/v1/embeddings')
        errors = [APIStatusError('secret-body', response=httpx.Response(code, request=request), body=None)
                  for code in (401, 402, 429, 500)]
        errors += [APIConnectionError(request=request), APITimeoutError(request=request)]
        for error in errors:
            sdk = Mock()
            sdk.embeddings.create.side_effect = error
            api = APIClient(Settings(api_key=''), sdk)
            with self.subTest(error=type(error)), self.assertRaises(ProviderError) as raised:
                api.embeddings(['text'])
            self.assertNotIn('secret-body', str(raised.exception))

    def test_verify_provider_models_catalog(self):
        settings = Settings(api_key='')
        sdk = Mock()
        sdk.get.return_value = {
            'data': [
                {'id': LLM_MODEL_ID, 'owned_by': 'alibaba'},
                {'id': EMBEDDING_MODEL_ID, 'owned_by': 'google'},
            ]
        }
        result = APIClient(settings, sdk).verify_provider()
        sdk.get.assert_called_once_with('/models', cast_to=dict)
        self.assertEqual(result['provider'], 'gapgpt')
        self.assertEqual(result['llm']['id'], LLM_MODEL_ID)
        self.assertEqual(result['embedding']['id'], EMBEDDING_MODEL_ID)

    def test_missing_model(self):
        sdk = Mock()
        sdk.get.return_value = {'data': [{'id': 'unrelated-model'}]}
        with self.assertRaises(ProviderError):
            APIClient(Settings(api_key=''), sdk).verify_provider()

    def test_chat_json_fallback(self):
        request = httpx.Request('POST', 'https://api.gapgpt.ir/v1/chat/completions')
        first = APIStatusError('bad format', response=httpx.Response(400, request=request), body=None)
        ok = Mock()
        sdk = Mock()
        sdk.chat.completions.create.side_effect = [first, ok]
        api = APIClient(Settings(api_key=''), sdk)
        self.assertIs(api.chat_completions(
            [{'role': 'user', 'content': 'hi'}], temperature=0.2, top_p=1.0, max_tokens=10), ok)
        self.assertEqual(sdk.chat.completions.create.call_count, 2)
