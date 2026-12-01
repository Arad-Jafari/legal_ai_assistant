"""LegalAssistant orchestration tests with injected mocked dependencies."""
from __future__ import annotations

import unittest
from unittest.mock import Mock

from ai.generation_types import GenerationRequest, GenerationResponse, GenerationUsage
from ai.orchestrator import LegalAssistant
from ai.pipeline_types import AssistantRequest
from config import Settings
from rag.retrieval_types import (
    BuiltContext,
    ContextBlock,
    LegalReference,
    RetrievalAuthorizationError,
    RetrievalResponse,
    SourceReference,
)


def _source(record_id='civil-00011'):
    return SourceReference(
        record_id=record_id, law_name='قانون مدنی', article_number='10', article_label='ماده 10',
        legal_status='unverified', requires_review=True, source_file='قانون-مدني.pdf', page_start=1,
    )


def _context(question='پرسش'):
    src = _source()
    return BuiltContext(
        original_query=question,
        blocks=[ContextBlock('S1', 'civil-00011', 'متن ماده ۱۰', src, True)],
        rendered_text='ctx', included_count=1, omitted_count=0, character_count=3,
        character_budget=1000, passage_budget=5, warnings=[],
        evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
    )


def _retrieval(question='پرسش', evidence='CANDIDATE_EVIDENCE_AVAILABLE', passages=None, usage=None):
    return RetrievalResponse(
        original_query=question, normalized_query=question, mode='auto', effective_mode='semantic',
        passages=passages or [], detected_references=[], evidence_status=evidence,
        candidate_count=1, returned_count=1 if passages else 0,
        warnings=[], usage=usage or dict(logical_api_requests=1, available_prompt_tokens=4,
                                         available_total_tokens=4, usage_complete=True),
        timings=dict(total_retrieval_seconds=0.01),
    )


class OrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(api_key='')
        self.retriever = Mock()
        self.context_builder = Mock()
        self.generator = Mock()
        self.assistant = LegalAssistant(
            self.settings,
            retriever=self.retriever,
            context_builder=self.context_builder,
            generator=self.generator,
            open_store=False,
        )

    def test_semantic_success_maps_response(self):
        question = 'قرارداد خصوصی تحت چه شرایطی اعتبار قانونی دارد؟'
        retrieval = _retrieval(question)
        context = _context(question)
        self.retriever.retrieve.return_value = retrieval
        self.context_builder.build.return_value = context
        self.generator.generate.return_value = GenerationResponse(
            status='ANSWERED',
            answer='قرارداد خصوصی در صورت عدم مخالفت صریح قانون نافذ است [S1].',
            cited_source_ids=['S1'],
            sources=[_source()],
            warnings=['این پاسخ بر اساس متون حقوقی موجود در پایگاه دانش تهیه شده است. '
                      'اعتبار، کامل بودن و آخرین اصلاحات منابع باید با مراجع رسمی بررسی شود.',
                      "civil-00011 legal_status='unverified'",
                      'civil-00011 requires_review=true'],
            usage=GenerationUsage(self.settings.llm_model, self.settings.llm_model, 10, 5, 15, 1, 0.2, True, 'stop'),
            available_source_ids=['S1'],
            system_prompt_fingerprint='eff',
            system_prompt_file_sha256='file',
        )
        response = self.assistant.ask(question, allow_live=True)
        self.assertEqual(response.status, 'ANSWERED')
        self.assertEqual(response.cited_source_ids, ['S1'])
        self.assertEqual(response.sources[0].record_id, 'civil-00011')
        self.assertEqual(response.sources[0].source_id, 'S1')
        self.assertTrue(any('مراجع رسمی' in item for item in response.warnings))
        self.assertEqual(response.usage.total_logical_api_requests, 2)
        self.assertEqual(response.usage.embedding.logical_api_requests, 1)
        self.assertEqual(response.usage.generation.logical_api_requests, 1)
        self.assertIsNotNone(response.timings.total_pipeline_seconds)
        gen_req = self.generator.generate.call_args.args[0]
        self.assertIsInstance(gen_req, GenerationRequest)
        self.assertTrue(gen_req.allow_generation)
        self.assertEqual(gen_req.context.blocks[0].source_id, 'S1')

    def test_authorization_required_without_live(self):
        question = 'پرسش معنایی'
        self.retriever.retrieve.side_effect = RetrievalAuthorizationError('embeddings require live')
        response = self.assistant.ask(question, allow_live=False)
        self.assertEqual(response.status, 'AUTHORIZATION_REQUIRED')
        self.assertEqual(response.usage.total_logical_api_requests, 0)
        self.generator.generate.assert_not_called()

    def test_no_evidence_short_circuit(self):
        question = 'پرسش بدون شاهد'
        retrieval = _retrieval(question, evidence='NO_RESULTS', usage=dict(
            logical_api_requests=0, available_prompt_tokens=None, available_total_tokens=None, usage_complete=True,
        ))
        empty = BuiltContext(
            original_query=question, blocks=[], rendered_text='empty', included_count=0, omitted_count=0,
            character_count=1, character_budget=100, passage_budget=5, warnings=[], evidence_status='NO_RESULTS',
        )
        self.retriever.retrieve.return_value = retrieval
        self.context_builder.build.return_value = empty
        self.generator.generate.return_value = GenerationResponse(
            status='INSUFFICIENT_EVIDENCE',
            answer='بر اساس منابع حقوقی موجود، اطلاعات کافی برای پاسخ قطعی به این سؤال در دسترس نیست.',
            cited_source_ids=[], sources=[],
            usage=GenerationUsage(self.settings.llm_model, None, None, None, None, 0, 0.0, False),
        )
        response = self.assistant.ask(question, allow_live=False)
        self.assertEqual(response.status, 'INSUFFICIENT_EVIDENCE')
        self.assertEqual(response.usage.total_logical_api_requests, 0)
        self.assertEqual(self.generator.generate.call_args.args[0].allow_generation, False)

    def test_ambiguous_short_circuit(self):
        question = 'ماده ۱'
        retrieval = RetrievalResponse(
            original_query=question, normalized_query=question, mode='exact', effective_mode='exact',
            passages=[], detected_references=[], evidence_status='AMBIGUOUS_REFERENCE',
            candidate_count=0, returned_count=0, warnings=[],
            usage=dict(logical_api_requests=0, usage_complete=True),
            timings={}, ambiguous_references=[LegalReference('ماده 1', '1', 'ماده', None, ambiguous=True)],
            exact_lookup_status='ambiguous',
        )
        empty = BuiltContext(
            original_query=question, blocks=[], rendered_text='x', included_count=0, omitted_count=0,
            character_count=1, character_budget=100, passage_budget=5, warnings=[],
            evidence_status='AMBIGUOUS_REFERENCE',
        )
        self.retriever.retrieve.return_value = retrieval
        self.context_builder.build.return_value = empty
        self.generator.generate.return_value = GenerationResponse(
            status='CLARIFICATION_REQUIRED', answer=None, cited_source_ids=[], sources=[],
            clarification_question='کدام قانون؟',
            usage=GenerationUsage(self.settings.llm_model, None, None, None, None, 0, 0.0, False),
        )
        response = self.assistant.ask(question, mode='exact', allow_live=False)
        self.assertEqual(response.status, 'CLARIFICATION_REQUIRED')
        self.assertEqual(response.usage.total_logical_api_requests, 0)

    def test_invalid_citations_not_exposed_as_answer(self):
        question = 'پرسش'
        self.retriever.retrieve.return_value = _retrieval(question)
        self.context_builder.build.return_value = _context(question)
        self.generator.generate.return_value = GenerationResponse(
            status='INVALID_CITATIONS', answer=None, cited_source_ids=[], sources=[],
            validation_errors=['Unknown source identifier in clarification_question: S99'],
            unvalidated_answer_preview='preview',
            usage=GenerationUsage(self.settings.llm_model, self.settings.llm_model, 1, 1, 2, 1, 0.1, True, 'stop'),
            available_source_ids=['S1'],
            outcome_class='application_rejection',
        )
        response = self.assistant.ask(question, allow_live=True)
        self.assertEqual(response.status, 'INVALID_CITATIONS')
        self.assertIsNone(response.answer)
        self.assertEqual(response.sources, [])

    def test_request_isolation_across_calls(self):
        question = 'پرسش'
        self.retriever.retrieve.return_value = _retrieval(question)
        self.context_builder.build.return_value = _context(question)

        def gen_side_effect(req):
            return GenerationResponse(
                status='ANSWERED',
                answer=f'پاسخ برای {req.question} [S1]',
                cited_source_ids=['S1'],
                sources=[_source()],
                warnings=['w1'],
                usage=GenerationUsage(self.settings.llm_model, self.settings.llm_model, 2, 2, 4, 1, 0.1, True, 'stop'),
                available_source_ids=['S1'],
            )

        self.generator.generate.side_effect = gen_side_effect
        first = self.assistant.ask('پرسش یک', allow_live=True)
        second = self.assistant.ask('پرسش دو', allow_live=True)
        self.assertNotEqual(first.request_id, second.request_id)
        self.assertIn('پرسش یک', first.answer)
        self.assertIn('پرسش دو', second.answer)
        self.assertEqual(first.usage.total_logical_api_requests, 2)
        self.assertEqual(second.usage.total_logical_api_requests, 2)
        first.warnings.append('mutated')
        self.assertNotIn('mutated', second.warnings)

    def test_typed_request_and_invalid_question(self):
        bad = self.assistant.ask(AssistantRequest(question='  '))
        self.assertEqual(bad.status, 'INVALID_REQUEST')
        self.retriever.retrieve.assert_not_called()

    def test_provider_error_propagation(self):
        from ai.api_client import ProviderError
        self.retriever.retrieve.side_effect = ProviderError('Provider rate limit reached')
        response = self.assistant.ask('پرسش', allow_live=True)
        self.assertEqual(response.status, 'PROVIDER_ERROR')
        self.generator.generate.assert_not_called()
