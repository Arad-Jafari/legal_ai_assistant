"""CLI tests for main.py."""
import io
import json
import unittest
from unittest.mock import Mock, patch

from ai.pipeline_types import AssistantResponse, PipelineUsage, PipelineTimings, CitedSourceView
from config import Settings
import main as main_mod


def _response(status='ANSWERED', **kwargs):
    base = dict(
        request_id='rid',
        status=status,
        question='پرسش',
        answer='پاسخ [S1]' if status == 'ANSWERED' else None,
        sources=[CitedSourceView(
            source_id='S1', record_id='civil-00011', law_name='قانون مدنی',
            article_label='ماده 10', legal_status='unverified', requires_review=True,
            source_file='قانون-مدني.pdf', page_start=1,
        )] if status == 'ANSWERED' else [],
        cited_source_ids=['S1'] if status == 'ANSWERED' else [],
        warnings=["civil-00011 legal_status='unverified'"],
        usage=PipelineUsage(total_logical_api_requests=0),
        timings=PipelineTimings(total_pipeline_seconds=0.01),
    )
    base.update(kwargs)
    return AssistantResponse(**base)


class MainCliTests(unittest.TestCase):
    def test_help(self):
        with patch('sys.stdout', new_callable=io.StringIO) as out:
            with self.assertRaises(SystemExit) as raised:
                main_mod.main(['--help'])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn('--live', out.getvalue())

    def test_offline_query_no_paid_flag(self):
        settings = Settings(api_key='')
        assistant = Mock()
        assistant.settings = settings
        assistant.ask.return_value = _response('AUTHORIZATION_REQUIRED', answer=None, sources=[], cited_source_ids=[],
                                               warnings=[], limitations=['need live'])
        assistant.close = Mock()
        with patch('main.load_settings', return_value=settings), \
             patch('main.LegalAssistant.create', return_value=assistant), \
             patch('sys.stdout', new_callable=io.StringIO) as out, \
             patch('sys.stderr', new_callable=io.StringIO):
            code = main_mod.main(['--query', 'قرارداد خصوصی؟'])
        self.assertEqual(code, 2)
        self.assertFalse(assistant.ask.call_args.args[0].allow_live)
        self.assertIn('AUTHORIZATION_REQUIRED', out.getvalue() + str(assistant.ask.return_value.status))

    def test_json_output_clean(self):
        settings = Settings(api_key='')
        assistant = Mock()
        assistant.settings = settings
        assistant.ask.return_value = _response('ANSWERED')
        assistant.close = Mock()
        with patch('main.load_settings', return_value=settings), \
             patch('main.LegalAssistant.create', return_value=assistant), \
             patch('sys.stdout', new_callable=io.StringIO) as out, \
             patch('sys.stderr', new_callable=io.StringIO):
            code = main_mod.main(['--query', 'پرسش', '--live', '--json'])
        self.assertEqual(code, 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload['status'], 'ANSWERED')
        self.assertEqual(payload['cited_source_ids'], ['S1'])

    def test_invalid_args(self):
        with self.assertRaises(SystemExit):
            main_mod.main([])

    def test_interactive_exit(self):
        settings = Settings(api_key='')
        assistant = Mock()
        assistant.settings = settings
        assistant.knowledge_base_count.return_value = 2661
        assistant.close = Mock()
        with patch('main.load_settings', return_value=settings), \
             patch('main.LegalAssistant.create', return_value=assistant), \
             patch('builtins.input', side_effect=['/exit']), \
             patch('sys.stdout', new_callable=io.StringIO):
            code = main_mod.main(['--interactive'])
        self.assertEqual(code, 0)
        assistant.ask.assert_not_called()

    def test_interactive_empty_and_question(self):
        settings = Settings(api_key='')
        assistant = Mock()
        assistant.settings = settings
        assistant.knowledge_base_count.return_value = 2661
        assistant.ask.return_value = _response('INSUFFICIENT_EVIDENCE', answer='ندارد', sources=[], cited_source_ids=[])
        assistant.close = Mock()
        with patch('main.load_settings', return_value=settings), \
             patch('main.LegalAssistant.create', return_value=assistant), \
             patch('builtins.input', side_effect=['', 'پرسش تست', '/exit']), \
             patch('sys.stdout', new_callable=io.StringIO):
            code = main_mod.main(['--interactive'])
        self.assertEqual(code, 0)
        self.assertEqual(assistant.ask.call_count, 1)

    def test_query_keyboard_interrupt_returns_130(self):
        settings = Settings(api_key='')
        assistant = Mock()
        assistant.settings = settings
        assistant.ask.side_effect = KeyboardInterrupt()
        assistant.close = Mock()
        with patch('main.load_settings', return_value=settings), \
             patch('main.LegalAssistant.create', return_value=assistant), \
             patch('sys.stdout', new_callable=io.StringIO), \
             patch('sys.stderr', new_callable=io.StringIO):
            code = main_mod.main(['--query', 'پرسش', '--live'])
        self.assertEqual(code, 130)
        assistant.close.assert_called()

    def test_interactive_keyboard_interrupt_on_input(self):
        settings = Settings(api_key='')
        assistant = Mock()
        assistant.settings = settings
        assistant.knowledge_base_count.return_value = 2661
        assistant.close = Mock()
        with patch('main.load_settings', return_value=settings), \
             patch('main.LegalAssistant.create', return_value=assistant), \
             patch('builtins.input', side_effect=KeyboardInterrupt()), \
             patch('sys.stdout', new_callable=io.StringIO):
            code = main_mod.main(['--interactive'])
        self.assertEqual(code, 130)
