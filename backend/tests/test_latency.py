"""Backend latency scopes preserve serialization and omit question contents."""
import json
from types import SimpleNamespace
from unittest.mock import Mock
from django.test import SimpleTestCase, override_settings
from apps.assistant import rag_service


@override_settings(RAG_LIVE_ENABLED=False)
class BackendLatencyTests(SimpleTestCase):
    def tearDown(self):
        rag_service.configure_assistant_factory(None)

    def test_lock_initialization_and_request_scope(self):
        assistant = Mock()
        result = SimpleNamespace(status='PARTIAL_EVIDENCE')
        assistant.ask.return_value = result
        factory = Mock(return_value=assistant)
        rag_service.configure_assistant_factory(factory)
        with self.assertLogs('ai.latency', 'INFO') as captured:
            self.assertIs(rag_service.ask_legal_question('private legal question'), result)
        rows = [json.loads(record.getMessage().removeprefix('latency ')) for record in captured.records]
        self.assertEqual(len({row['request_id'] for row in rows}), 1)
        stages = {row['stage'] for row in rows if row['event'] == 'stage'}
        self.assertTrue({'backend_rag_total', 'backend_lock_wait', 'backend_assistant_initialization'} <= stages)
        self.assertNotIn('private legal question', '\n'.join(captured.output))
        factory.assert_called_once()
        self.assertTrue(rag_service._lock.acquire(blocking=False))
        rag_service._lock.release()

    def test_failure_releases_lock(self):
        assistant = Mock()
        assistant.ask.side_effect = RuntimeError('private exception')
        rag_service.configure_assistant_factory(lambda: assistant)
        with self.assertLogs('ai.latency', 'INFO') as captured:
            with self.assertRaises(RuntimeError):
                rag_service.ask_legal_question('private question')
        self.assertNotIn('private exception', '\n'.join(captured.output))
        self.assertTrue(rag_service._lock.acquire(blocking=False))
        rag_service._lock.release()
