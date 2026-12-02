"""Offline latency correlation, timing arithmetic, privacy and failure tests."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock
from ai.latency import traced, span, metrics, request_id, _trace
from ai.api_client import APIClient
from ai.llm_client import LLMClient
from config import Settings


def events(records):
    return [json.loads(row.getMessage().removeprefix('latency ')) for row in records
            if row.name == 'ai.latency']


class LatencyTests(unittest.TestCase):
    def test_monotonic_nested_exclusive_and_context_reset(self):
        @traced('pipeline')
        def run():
            identifier = request_id()
            with span('provider'):
                metrics(prompt_tokens=7, forbidden='secret text')
            return identifier
        ticks = iter(range(100))
        with patch('ai.latency.perf_counter', side_effect=lambda: next(ticks)), self.assertLogs('ai.latency', 'INFO') as logs:
            identifier = run()
        rows = events(logs.records)
        self.assertEqual({row['request_id'] for row in rows}, {identifier})
        self.assertNotIn('secret text', '\n'.join(logs.output))
        summary = rows[-1]
        root, child = summary['spans']
        self.assertEqual(child['parent_span_id'], root['span_id'])
        self.assertEqual(root['exclusive_seconds'] + child['duration_seconds'], root['duration_seconds'])
        self.assertIsNone(_trace.get())

    def test_failure_logged_without_exception_contents(self):
        @traced('pipeline')
        def fail():
            with span('provider'):
                raise RuntimeError('secret-exception')
        with self.assertLogs('ai.latency', 'INFO') as logs:
            with self.assertRaises(RuntimeError):
                fail()
        self.assertFalse(events(logs.records)[0]['success'])
        self.assertNotIn('secret-exception', '\n'.join(logs.output))
        self.assertIsNone(_trace.get())

    def test_actual_generation_usage_no_content_leak_and_parameters_unchanged(self):
        settings = Settings(api_key='')
        sdk = Mock()
        sdk.chat.completions.create.return_value = SimpleNamespace(
            model=settings.llm_model, choices=[SimpleNamespace(finish_reason='stop',
                message=SimpleNamespace(content='{"private-answer":true}', reasoning_content='private-reasoning'))],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15,
                completion_tokens_details=SimpleNamespace(reasoning_tokens=3)))
        llm = LLMClient(settings, APIClient(settings, sdk))
        @traced('pipeline')
        def run():
            return llm.complete([{'role': 'user', 'content': 'private-question'}])
        with self.assertLogs('ai.latency', 'INFO') as logs:
            self.assertEqual(run().finish_reason, 'stop')
        output = '\n'.join(logs.output)
        for secret in ('private-question', 'private-answer', 'private-reasoning'):
            self.assertNotIn(secret, output)
        self.assertTrue(any(row.get('reasoning_tokens') == 3 for row in events(logs.records)))
        kwargs = sdk.chat.completions.create.call_args.kwargs
        self.assertEqual(kwargs['max_tokens'], 4096)
        self.assertEqual(kwargs['response_format'], {'type': 'json_object'})
        self.assertEqual(set(kwargs), {'model', 'messages', 'temperature', 'top_p', 'max_tokens', 'response_format'})

    def test_http_attempt_hooks_and_correlation(self):
        import httpx
        api = APIClient(Settings(api_key=''))
        @traced('pipeline')
        def run():
            for code in (429, 200):
                req = httpx.Request('POST', 'https://api.gapgpt.ir/v1/chat/completions')
                api._count_request(req)
                api._response_headers(httpx.Response(code, request=req))
        with self.assertLogs('ai.latency', 'INFO') as logs:
            run()
        rows = events(logs.records)
        self.assertEqual(api.http_attempts, 2)
        self.assertEqual([r['http_status'] for r in rows if 'http_status' in r], [429, 200])
        self.assertEqual(sum(r.get('http_attempt_started', False) for r in rows), 2)

    def test_existing_pipeline_integration_emits_stage_logs(self):
        from tests.test_pipeline_integration import PipelineIntegrationTests
        with self.assertLogs('ai.latency', 'INFO') as logs:
            PipelineIntegrationTests('test_request_to_validated_answer').test_request_to_validated_answer()
        stages = {r['stage'] for r in events(logs.records) if r['event'] == 'stage'}
        self.assertTrue({'pipeline', 'context_construction', 'generation', 'prompt_construction',
                         'json_parsing', 'citation_validation'} <= stages)
