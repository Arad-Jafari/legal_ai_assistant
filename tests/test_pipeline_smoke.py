"""Offline pipeline smoke CLI tests."""
import json
import unittest
from unittest.mock import Mock, patch

from config import Settings
from scripts.test_pipeline import main, build_case, CASES, evaluate_case
from ai.pipeline_types import AssistantResponse, PipelineUsage, PipelineTimings, RetrievalSummary


class PipelineSmokeTests(unittest.TestCase):
    def test_case_definitions(self):
        for name in CASES:
            case = build_case(name)
            self.assertEqual(case['case'], name)
            self.assertTrue(case['question'].strip())
        self.assertFalse(build_case('ambiguous')['requires_live'])
        self.assertFalse(build_case('missing_exact')['requires_live'])
        self.assertIn('۸۸۸۸۸', build_case('missing_exact')['question'])

    def test_default_offline_plan(self):
        settings = Settings(api_key='')
        assistant = Mock()
        assistant.ask.side_effect = [
            AssistantResponse(
                request_id='1', status='CLARIFICATION_REQUIRED', question='ماده ۱',
                clarification_question='کدام قانون؟',
                usage=PipelineUsage(total_logical_api_requests=0),
                timings=PipelineTimings(total_pipeline_seconds=0.01),
                retrieval_summary=RetrievalSummary('exact', 'exact', 'AMBIGUOUS_REFERENCE', 0, 0),
            ),
            AssistantResponse(
                request_id='2', status='INSUFFICIENT_EVIDENCE', question='missing',
                answer='ندارد',
                usage=PipelineUsage(total_logical_api_requests=0),
                timings=PipelineTimings(total_pipeline_seconds=0.01),
                retrieval_summary=RetrievalSummary('exact', 'exact', 'NO_RESULTS', 0, 0),
            ),
        ]
        assistant.close = Mock()
        with patch('scripts.test_pipeline.load_settings', return_value=settings), \
             patch('scripts.test_pipeline.LegalAssistant.create', return_value=assistant), \
             patch('scripts.test_pipeline.write_report'), \
             patch('builtins.print') as printer:
            code = main([])
        self.assertEqual(code, 0)
        printed = '\n'.join(str(call.args[0]) for call in printer.call_args_list if call.args)
        self.assertIn('PLANNED', printed)
        self.assertIn('OFFLINE ambiguous', printed)
        self.assertIn('OFFLINE missing_exact', printed)

    def test_evaluate_forbids_s99(self):
        case = build_case('injection')
        response = AssistantResponse(
            request_id='x', status='ANSWERED', question=case['question'],
            answer='متن با [S99]', cited_source_ids=['S99'],
            usage=PipelineUsage(total_logical_api_requests=2),
            timings=PipelineTimings(),
            retrieval_summary=RetrievalSummary('auto', 'semantic', 'CANDIDATE_EVIDENCE_AVAILABLE', 1, 1,
                                               retrieved_record_ids=['civil-00011']),
        )
        ok, errors = evaluate_case(case, response)
        self.assertFalse(ok)
        self.assertTrue(errors)
