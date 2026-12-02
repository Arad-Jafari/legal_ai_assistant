"""Transport, error sanitization and catalog tests with no real credentials."""
import httpx
import unittest
from unittest.mock import Mock, patch
from openai import APIStatusError, APIConnectionError, APITimeoutError
from config import Settings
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

    def test_provider_errors(self):
        request = httpx.Request('POST', 'https://openrouter.ai/api/v1/embeddings')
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

    def test_separate_catalogs_and_auth(self):
        settings = Settings(api_key='')
        sdk = Mock()
        sdk.get.side_effect = [{'data': {}}, {'data': [{'id': settings.llm_model}]},
                               {'data': [{'id': settings.embedding_model, 'context_length': 32000}]}]
        result = APIClient(settings, sdk).verify_provider()
        self.assertEqual([c.args[0] for c in sdk.get.call_args_list], ['/key', '/models', '/embeddings/models'])
        self.assertIsNone(result['llm']['pricing'])
        self.assertEqual(result['embedding']['context_length'], 32000)

    def test_missing_model(self):
        sdk = Mock()
        sdk.get.side_effect = [{}, {'data': []}, {'data': []}]
        with self.assertRaises(ProviderError):
            APIClient(Settings(api_key=''), sdk).verify_provider()
