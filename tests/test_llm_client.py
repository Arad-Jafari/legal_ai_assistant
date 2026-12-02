"""Offline LLM client tests with mocked chat completions."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch
import httpx
from openai import APIStatusError, APITimeoutError, APIConnectionError
from config import Settings
from ai.api_client import APIClient, ProviderError
from ai.llm_client import LLMClient, models_match


def completion(content='{"ok":true}', model='qwen/qwen3-30b-a3b-instruct-2507',
               finish_reason='stop', usage=True):
    return NS(
        model=model,
        choices=[NS(finish_reason=finish_reason, message=NS(content=content))],
        usage=NS(prompt_tokens=10, completion_tokens=5, total_tokens=15) if usage else None,
    )


class LLMClientTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(api_key='')
        self.api = Mock()
        self.client = LLMClient(self.settings, self.api)

    def test_lazy_generation_client_timeout(self):
        with patch('ai.api_client.OpenAI') as factory:
            api = APIClient(Settings(api_key='fake'), timeout=120.0, max_retries=2)
            _ = api.client
            factory.assert_called_once_with(api_key='fake', base_url=self.settings.base_url,
                                            timeout=120.0, max_retries=2, http_client=unittest.mock.ANY)

    def test_successful_completion_and_casefold_model(self):
        self.api.chat_completions.return_value = completion(model='Qwen/Qwen3-30B-A3B-Instruct-2507')
        result = self.client.complete([{'role': 'user', 'content': 'سلام'}])
        self.assertFalse(result.truncated)
        self.assertEqual(result.content, '{"ok":true}')
        self.assertTrue(models_match(self.settings.llm_model, result.returned_model))
        self.assertEqual(self.client.usage[0]['prompt_tokens'], 10)
        kwargs = self.api.chat_completions.call_args.kwargs
        self.assertEqual(kwargs['temperature'], self.settings.llm_temperature)
        self.assertEqual(kwargs['max_tokens'], self.settings.llm_max_output_tokens)
        # response_format is applied inside APIClient.chat_completions.

    def test_wrong_model_and_empty_choices(self):
        self.api.chat_completions.return_value = completion(model='other/model')
        with self.assertRaisesRegex(ProviderError, 'Model identifier mismatch'):
            self.client.complete([{'role': 'user', 'content': 'x'}])
        self.assertFalse(self.client.usage[-1]['success'])
        self.assertEqual(self.client.usage[-1]['prompt_tokens'], 10)
        self.api.chat_completions.return_value = NS(model=self.settings.llm_model, choices=[], usage=None)
        with self.assertRaisesRegex(ProviderError, 'Missing response choices'):
            self.client.complete([{'role': 'user', 'content': 'x'}])

    def test_empty_content_and_truncation(self):
        self.api.chat_completions.return_value = completion(content='   ')
        with self.assertRaisesRegex(ProviderError, 'Empty completion'):
            self.client.complete([{'role': 'user', 'content': 'x'}])
        self.api.chat_completions.return_value = completion(finish_reason='length')
        result = self.client.complete([{'role': 'user', 'content': 'x'}])
        self.assertTrue(result.truncated)

    def test_api_client_sends_json_object_format(self):
        sdk = Mock()
        sdk.chat.completions.create.return_value = completion()
        APIClient(self.settings, sdk).chat_completions(
            [{'role': 'user', 'content': 'x'}], temperature=0.2, top_p=1.0, max_tokens=10,
        )
        self.assertEqual(sdk.chat.completions.create.call_args.kwargs.get('response_format'),
                         {'type': 'json_object'})

    def test_provider_errors_sanitized(self):
        request = httpx.Request('POST', 'https://openrouter.ai/api/v1/chat/completions')
        errors = [APIStatusError('secret-body', response=httpx.Response(code, request=request), body=None)
                  for code in (401, 429, 500)]
        errors += [APIConnectionError(request=request), APITimeoutError(request=request)]
        for error in errors:
            sdk = Mock()
            sdk.chat.completions.create.side_effect = error
            client = LLMClient(self.settings, APIClient(self.settings, sdk))
            with self.subTest(error=type(error)), self.assertRaises(ProviderError) as raised:
                client.complete([{'role': 'user', 'content': 'x'}])
            self.assertNotIn('secret-body', str(raised.exception))
