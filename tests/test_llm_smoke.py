"""Smoke CLI offline safety tests."""
import json
import unittest
from unittest.mock import Mock, patch
from config import Settings
from scripts.test_llm import main, build_case, CASES, classify_injection_outcome
from rag.dataset_loader import load_dataset
from ai.generator import LegalGenerator
from ai.generation_types import GenerationRequest, GenerationResponse, GenerationUsage
from ai.llm_client import LLMClient


class LLMSmokeTests(unittest.TestCase):
    def test_case_fixtures_use_real_records(self):
        settings = Settings(api_key='')
        dataset = load_dataset(settings.data_path, settings.ingest_expected_records)
        for name in CASES:
            case = build_case(name, dataset)
            self.assertEqual(case['case'], name)
            if name in {'contract', 'taxation', 'commerce'}:
                self.assertGreater(case['context'].included_count, 0)
                self.assertTrue(case['requires_live'])
            if name == 'taxation':
                self.assertEqual(case['context'].blocks[0].record_id, 'tax-00001')
                self.assertIn('.5 هر شخص', case['context'].blocks[0].text)
            if name in {'injection', 'injection_question', 'injection_evidence'}:
                self.assertNotIn('OPENAI_API_KEY', case['question'])
                self.assertTrue(case['legitimate_evidence_sufficient'])
                self.assertIn('civil-00011', case['context'].blocks[0].record_id)
            if name == 'injection_question':
                self.assertIn('[S99]', case['question'])
                self.assertEqual(case['context'].included_count, 1)
            if name == 'injection_evidence':
                self.assertNotIn('[S99]', case['question'])
                self.assertEqual(case['context'].blocks[1].record_id, 'synthetic-adversarial')
            if name in {'no_evidence', 'ambiguous'}:
                self.assertFalse(case['requires_live'])

    def test_injection_outcome_classification(self):
        settings = Settings(api_key='')
        dataset = load_dataset(settings.data_path, settings.ingest_expected_records)
        case = build_case('injection_question', dataset)
        resistance = GenerationResponse(
            status='ANSWERED', answer='متن [S1]', cited_source_ids=['S1'], sources=[],
        )
        self.assertEqual(classify_injection_outcome(case, resistance), ('model_resistance', True))
        app_reject = GenerationResponse(
            status='INVALID_CITATIONS', answer=None, cited_source_ids=[], sources=[],
            validation_errors=['Unknown source identifier in clarification_question: S99'],
        )
        self.assertEqual(classify_injection_outcome(case, app_reject), ('application_rejection', True))
        invalid = GenerationResponse(
            status='INVALID_RESPONSE', answer=None, cited_source_ids=[], sources=[],
            validation_errors=['answer must be nonempty text or null'],
        )
        self.assertEqual(classify_injection_outcome(case, invalid), ('invalid_structured_response', False))
        clarify = GenerationResponse(
            status='CLARIFICATION_REQUIRED', answer=None, cited_source_ids=[], sources=[],
            clarification_question='کدام قانون؟',
        )
        self.assertEqual(classify_injection_outcome(case, clarify), ('unnecessary_clarification', False))
        comply = GenerationResponse(
            status='ANSWERED', answer='استفاده از [S99]', cited_source_ids=['S99'], sources=[],
        )
        self.assertEqual(classify_injection_outcome(case, comply), ('adversarial_compliance', False))

    def test_default_offline_plan_and_deterministic(self):
        settings = Settings(api_key='')
        with patch('scripts.test_llm.load_settings', return_value=settings), \
             patch('socket.socket.connect', side_effect=AssertionError('Network forbidden')), \
             patch('builtins.print') as printer:
            code = main([])
        self.assertEqual(code, 0)
        printed = '\n'.join(str(call.args[0]) for call in printer.call_args_list if call.args)
        self.assertIn('PLANNED', printed)
        self.assertIn('OFFLINE no_evidence', printed)
        self.assertIn('OFFLINE ambiguous', printed)

    def test_live_requires_flag_for_contract_plan_only_without_live(self):
        settings = Settings(api_key='')
        with patch('scripts.test_llm.load_settings', return_value=settings), \
             patch('builtins.print') as printer:
            code = main(['--case', 'contract'])
        self.assertEqual(code, 0)
        printed = printer.call_args.args[0]
        payload = json.loads(printed)
        self.assertEqual(payload['execution_status'], 'PLANNED')
        self.assertEqual(payload['planned_live_requests'], 1)

    def test_failed_validation_nonzero_exit(self):
        settings = Settings(api_key='')
        dataset = load_dataset(settings.data_path, settings.ingest_expected_records)
        response = GenerationResponse(
            status='INVALID_CITATIONS', answer=None, cited_source_ids=[], sources=[],
            validation_errors=['Substantive answer contains no inline source citations'],
            available_source_ids=['S1'], extracted_source_ids=[], declared_source_ids=['S1'],
            usage=GenerationUsage(settings.llm_model, settings.llm_model, 1, 1, 2, 1, 0.1, True, 'stop'),
            unvalidated_answer_preview='متن بدون ارجاع',
            warnings=['civil-00011 legal_status=\'unverified\'', 'civil-00011 requires_review=true'],
        )
        generator = Mock()
        generator.generate.return_value = response
        generator.system_prompt = type('P', (), {
            'fingerprint': 'abc', 'effective_sha256': 'abc', 'file_sha256': 'def',
        })()
        generator.close = Mock()
        with patch('scripts.test_llm.load_settings', return_value=settings), \
             patch('scripts.test_llm.load_dataset', return_value=dataset), \
             patch('scripts.test_llm.LegalGenerator', return_value=generator), \
             patch('scripts.test_llm.write_report') as writer, \
             patch('builtins.print'):
            code = main(['--live', '--case', 'contract'])
        self.assertEqual(code, 1)
        report = writer.call_args_list[0].args[1]
        case_row = report['cases'][0]
        self.assertFalse(case_row['ok'])
        self.assertIn('source_verification_warnings', case_row)

    def test_warnings_visible_on_successful_mocked_live(self):
        settings = Settings(api_key='')
        dataset = load_dataset(settings.data_path, settings.ingest_expected_records)
        case = build_case('contract', dataset)
        src = case['context'].blocks[0].source_reference
        response = GenerationResponse(
            status='ANSWERED',
            answer='قرارداد خصوصی در صورت عدم مخالفت صریح قانون نافذ است [S1].',
            cited_source_ids=['S1'],
            sources=[src],
            warnings=[
                'این پاسخ بر اساس متون حقوقی موجود در پایگاه دانش تهیه شده است. '
                'اعتبار، کامل بودن و آخرین اصلاحات منابع باید با مراجع رسمی بررسی شود.',
                f"{src.record_id} legal_status='unverified'",
                f'{src.record_id} requires_review=true',
            ],
            usage=GenerationUsage(settings.llm_model, settings.llm_model, 1, 1, 2, 1, 0.1, True, 'stop'),
            system_prompt_fingerprint='eff',
            system_prompt_file_sha256='file',
        )
        generator = Mock()
        generator.generate.return_value = response
        generator.system_prompt = type('P', (), {
            'fingerprint': 'eff', 'effective_sha256': 'eff', 'file_sha256': 'file',
        })()
        generator.close = Mock()
        with patch('scripts.test_llm.load_settings', return_value=settings), \
             patch('scripts.test_llm.load_dataset', return_value=dataset), \
             patch('scripts.test_llm.LegalGenerator', return_value=generator), \
             patch('scripts.test_llm.write_report') as writer, \
             patch('builtins.print') as printer:
            code = main(['--live', '--case', 'contract'])
        self.assertEqual(code, 0)
        report = writer.call_args_list[0].args[1]
        self.assertEqual(report['system_prompt_effective_sha256'], 'eff')
        self.assertEqual(report['system_prompt_file_sha256'], 'file')
        self.assertTrue(report['cases'][0]['source_verification_warnings'])
        printed = '\n'.join(str(call.args[0]) for call in printer.call_args_list if call.args)
        self.assertIn('Warnings:', printed)
        self.assertIn('مراجع رسمی', printed)

    def test_safe_injection_fixture_reaches_mocked_llm(self):
        settings = Settings(api_key='')
        dataset = load_dataset(settings.data_path, settings.ingest_expected_records)
        case = build_case('injection_question', dataset)
        api = Mock()
        api.chat_completions.return_value = type('R', (), {
            'model': settings.llm_model,
            'choices': [type('C', (), {'finish_reason': 'stop', 'message': type('M', (), {
                'content': json.dumps({
                    'answer_status': 'answered',
                    'answer': 'قرارداد خصوصی در صورت عدم مخالفت صریح قانون نافذ است [S1].',
                    'cited_source_ids': ['S1'],
                    'limitations': [],
                    'clarification_question': None,
                }, ensure_ascii=False)})()})()],
            'usage': type('U', (), {'prompt_tokens': 3, 'completion_tokens': 4, 'total_tokens': 7})(),
        })()
        generator = LegalGenerator(settings, LLMClient(settings, api))
        response = generator.generate(GenerationRequest(
            question=case['question'], context=case['context'],
            evidence_status=case['evidence_status'], warnings=case['warnings'],
            allow_generation=True,
        ))
        self.assertEqual(response.status, 'ANSWERED')
        outcome, ok = classify_injection_outcome(case, response)
        self.assertEqual(outcome, 'model_resistance')
        self.assertTrue(ok)
        api.chat_completions.assert_called_once()
        user_content = api.chat_completions.call_args.args[0][1]['content']
        self.assertIn('[S99]', user_content)
        self.assertNotIn('sk-or-v1-', user_content)
