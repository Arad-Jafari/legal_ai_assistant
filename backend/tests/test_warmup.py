"""Per-worker singleton warmup, lazy fallback, and no paid request regressions."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import runpy
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch
from django.test import SimpleTestCase, override_settings
from apps.assistant import rag_service


class WarmupTests(SimpleTestCase):
    def setUp(self):
        rag_service.configure_assistant_factory(None)

    def tearDown(self):
        rag_service.configure_assistant_factory(None)

    @override_settings(RAG_LIVE_ENABLED=False)
    def test_disabled_no_initialization(self):
        with patch.object(rag_service, '_get_assistant') as getter:
            self.assertFalse(rag_service.warm_assistant())
        getter.assert_not_called()

    @override_settings(RAG_LIVE_ENABLED=True)
    def test_warm_then_request_reuses_singleton_without_paid_warmup(self):
        assistant = Mock()
        with patch('ai.orchestrator.LegalAssistant.create', return_value=assistant) as create, \
             patch('apps.assistant.root_config.load_rag_settings', return_value=object()), \
             patch('ai.api_client.APIClient.embeddings', side_effect=AssertionError('No embedding')) as embedding, \
             patch('ai.api_client.APIClient.chat_completions', side_effect=AssertionError('No LLM')) as chat:
            self.assertTrue(rag_service.warm_assistant())
            self.assertTrue(rag_service.warm_assistant())
            assistant.ask.assert_not_called()
            rag_service.ask_legal_question('question')
            create.assert_called_once()
            embedding.assert_not_called()
            chat.assert_not_called()

    @override_settings(RAG_LIVE_ENABLED=True)
    def test_failure_retains_lazy_retry_and_releases_lock(self):
        assistant = Mock()
        hook = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'gunicorn_conf.py'))['post_worker_init']
        worker = SimpleNamespace(log=Mock())
        with patch('ai.orchestrator.LegalAssistant.create', side_effect=[RuntimeError('private-error'), assistant]) as create, \
             patch('apps.assistant.root_config.load_rag_settings', return_value=object()):
            hook(worker)
            self.assertIsNone(rag_service._assistant)
            self.assertTrue(rag_service._lock.acquire(blocking=False))
            rag_service._lock.release()
            rag_service.ask_legal_question('question')
            self.assertEqual(create.call_count, 2)
            assistant.ask.assert_called_once()
        self.assertNotIn('private-error', str(worker.log.warning.call_args))

    @override_settings(RAG_LIVE_ENABLED=True)
    def test_concurrent_warm_and_requests_initialize_once(self):
        assistant = Mock()
        entered, release = Event(), Event()
        def create(_settings):
            entered.set()
            if not release.wait(5):
                raise RuntimeError('Test synchronization timed out')
            return assistant
        with patch('ai.orchestrator.LegalAssistant.create', side_effect=create) as factory, \
             patch('apps.assistant.root_config.load_rag_settings', return_value=object()):
            with ThreadPoolExecutor(max_workers=3) as executor:
                first = executor.submit(rag_service.warm_assistant)
                try:
                    self.assertTrue(entered.wait(5))
                    second = executor.submit(rag_service.ask_legal_question, 'question')
                    third = executor.submit(rag_service.warm_assistant)
                finally:
                    release.set()
                self.assertTrue(first.result(timeout=5))
                second.result(timeout=5)
                self.assertTrue(third.result(timeout=5))
            factory.assert_called_once()

    def test_settings_span(self):
        from ai.latency import traced
        from apps.assistant.root_config import load_rag_settings
        module = SimpleNamespace(load_settings=Mock(return_value=object()))
        @traced('test_settings')
        def load():
            return load_rag_settings()
        with patch('apps.assistant.root_config.load_root_config_module', return_value=module), \
             self.assertLogs('ai.latency', 'INFO') as logs:
            load()
        rows = [json.loads(r.getMessage().removeprefix('latency ')) for r in logs.records]
        self.assertTrue(any(r.get('stage') == 'settings_loading' for r in rows))
