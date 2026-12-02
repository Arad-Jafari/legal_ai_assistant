"""Generation service precondition and integration tests with mocked LLM."""
import json
import unittest
from unittest.mock import Mock
from config import Settings
from ai.generator import LegalGenerator
from ai.generation_types import GenerationRequest
from ai.llm_client import LLMClient
from rag.retrieval_types import BuiltContext, ContextBlock, LegalReference, SourceReference


def _context(included=True, status='CANDIDATE_EVIDENCE_AVAILABLE'):
    src = SourceReference(record_id='civil-00011', law_name='قانون مدنی', article_number='10',
                          legal_status='unverified', requires_review=True)
    block = ContextBlock('S1', 'civil-00011', 'متن ماده ۱۰ قراردادهای خصوصی', src, included)
    return BuiltContext(
        original_query='پرسش', blocks=[block], rendered_text='ctx',
        included_count=int(included), omitted_count=int(not included), character_count=3,
        character_budget=1000, passage_budget=5, warnings=[], evidence_status=status,
    )


class GenerationServiceTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(api_key='')
        self.api = Mock()
        self.llm = LLMClient(self.settings, self.api)
        self.generator = LegalGenerator(self.settings, self.llm)

    def test_deterministic_no_evidence_and_ambiguous(self):
        empty = BuiltContext(
            original_query='q', blocks=[], rendered_text='', included_count=0, omitted_count=0,
            character_count=0, character_budget=1, passage_budget=1, warnings=[], evidence_status='NO_RESULTS',
        )
        none = self.generator.generate(GenerationRequest(
            question='پرسش', context=empty, evidence_status='NO_RESULTS', allow_generation=False,
        ))
        self.assertEqual(none.status, 'INSUFFICIENT_EVIDENCE')
        self.assertEqual(none.usage.logical_api_requests, 0)
        self.api.chat_completions.assert_not_called()
        ambiguous = self.generator.generate(GenerationRequest(
            question='ماده ۱', context=empty, evidence_status='AMBIGUOUS_REFERENCE',
            ambiguous_references=[LegalReference('ماده 1', '1', 'ماده', None, ambiguous=True)],
            allow_generation=False,
        ))
        self.assertEqual(ambiguous.status, 'CLARIFICATION_REQUIRED')
        self.assertIn('کدام قانون', ambiguous.clarification_question)
        self.api.chat_completions.assert_not_called()

    def test_upstream_failure(self):
        response = self.generator.generate(GenerationRequest(
            question='پرسش', context=_context(), evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            upstream_error='database unavailable', allow_generation=True,
        ))
        self.assertEqual(response.status, 'UPSTREAM_FAILURE')
        self.api.chat_completions.assert_not_called()

    def test_mocked_phase4_context_success_and_invalid_citation(self):
        payload = {
            'answer_status': 'answered',
            'answer': 'قرارداد خصوصی در صورت عدم مخالفت صریح قانون نافذ است [S1].',
            'cited_source_ids': ['S1'],
            'limitations': ['نیاز به بررسی رسمی'],
            'clarification_question': None,
        }
        self.api.chat_completions.return_value = type('R', (), {
            'model': self.settings.llm_model,
            'choices': [type('C', (), {'finish_reason': 'stop', 'message': type('M', (), {
                'content': json.dumps(payload, ensure_ascii=False)})()})()],
            'usage': type('U', (), {'prompt_tokens': 11, 'completion_tokens': 7, 'total_tokens': 18})(),
        })()
        response = self.generator.generate(GenerationRequest(
            question='قرارداد خصوصی تحت چه شرایطی اعتبار قانونی دارد؟',
            context=_context(), evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            warnings=['legal_status unverified'], allow_generation=True,
        ))
        self.assertEqual(response.status, 'ANSWERED')
        self.assertEqual(response.cited_source_ids, ['S1'])
        self.assertEqual(response.sources[0].record_id, 'civil-00011')
        self.assertEqual(response.usage.logical_api_requests, 1)
        self.assertTrue(any('مراجع رسمی' in item for item in response.warnings))
        self.api.chat_completions.assert_called_once()

        bad = dict(payload, answer='متن بدون ارجاع', cited_source_ids=['S1'])
        self.api.chat_completions.return_value.choices[0].message.content = json.dumps(bad, ensure_ascii=False)
        invalid = self.generator.generate(GenerationRequest(
            question='پرسش', context=_context(), evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(invalid.status, 'INVALID_CITATIONS')
        self.assertIsNone(invalid.answer)
        self.assertEqual(invalid.sources, [])
        self.assertEqual(invalid.cited_source_ids, [])
        self.assertTrue(invalid.validation_errors)
        self.assertEqual(invalid.declared_source_ids, ['S1'])
        self.assertEqual(invalid.extracted_source_ids, [])
        self.assertIsNotNone(invalid.unvalidated_answer_preview)
        self.assertEqual(invalid.usage.logical_api_requests, 1)
        self.assertEqual(invalid.usage.total_tokens, 18)

    def test_clarification_empty_answer_normalized_and_unknown_public_marker(self):
        clarification_payload = {
            'answer_status': 'clarification_required',
            'answer': '',
            'cited_source_ids': [],
            'limitations': [],
            'clarification_question': 'لطفاً قانون مورد نظر را مشخص کنید.',
        }
        self.api.chat_completions.return_value = type('R', (), {
            'model': self.settings.llm_model,
            'choices': [type('C', (), {'finish_reason': 'stop', 'message': type('M', (), {
                'content': json.dumps(clarification_payload, ensure_ascii=False)})()})()],
            'usage': type('U', (), {'prompt_tokens': 5, 'completion_tokens': 5, 'total_tokens': 10})(),
        })()
        clarified = self.generator.generate(GenerationRequest(
            question='پرسش', context=_context(), evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(clarified.status, 'CLARIFICATION_REQUIRED')
        self.assertIsNone(clarified.answer)
        self.assertTrue(clarified.clarification_question)

        bad_public = dict(
            clarification_payload,
            clarification_question='منبع [S99] موجود نیست؛ قانون را مشخص کنید.',
        )
        self.api.chat_completions.return_value.choices[0].message.content = json.dumps(
            bad_public, ensure_ascii=False,
        )
        rejected = self.generator.generate(GenerationRequest(
            question='پرسش', context=_context(), evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(rejected.status, 'INVALID_CITATIONS')
        self.assertIsNone(rejected.answer)
        self.assertEqual(rejected.outcome_class, 'application_rejection')
        self.assertTrue(any('clarification_question' in error for error in rejected.validation_errors))
        self.assertEqual(rejected.usage.logical_api_requests, 1)

    def test_nonempty_length_finish_maps_to_incomplete_generation(self):
        payload = {
            'answer_status': 'answered',
            'answer': 'پاسخ ناقص [S1]',
            'cited_source_ids': ['S1'],
            'limitations': [],
            'clarification_question': None,
        }
        self.api.chat_completions.return_value = type('R', (), {
            'model': self.settings.llm_model,
            'choices': [type('C', (), {'finish_reason': 'length', 'message': type('M', (), {
                'content': json.dumps(payload, ensure_ascii=False)})()})()],
            'usage': type('U', (), {'prompt_tokens': 11, 'completion_tokens': 4096, 'total_tokens': 4107})(),
        })()
        response = self.generator.generate(GenerationRequest(
            question='پرسش', context=_context(), evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(response.status, 'INCOMPLETE_GENERATION')
        self.assertIsNone(response.answer)
        self.assertEqual(response.finish_reason, 'length')

    def test_reasoning_exhaustion_maps_to_provider_error(self):
        self.api.chat_completions.return_value = type('R', (), {
            'model': self.settings.llm_model,
            'choices': [type('C', (), {
                'finish_reason': 'length',
                'message': type('M', (), {
                    'content': '',
                    'reasoning_content': 'استدلال بدون خروجی',
                })(),
            })()],
            'usage': type('U', (), {'prompt_tokens': 20, 'completion_tokens': 4096, 'total_tokens': 4116})(),
        })()
        response = self.generator.generate(GenerationRequest(
            question='پرسش', context=_context(), evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(response.status, 'PROVIDER_ERROR')
        self.assertTrue(any('reasoning' in item.lower() for item in response.limitations))
        self.assertEqual(self.api.chat_completions.call_args.kwargs['max_tokens'], 4096)
