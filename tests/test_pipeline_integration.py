"""Integration: mocked retrieval/LLM through real context builder and generator."""
from __future__ import annotations

import json
import unittest
from unittest.mock import Mock

from ai.generator import LegalGenerator
from ai.llm_client import LLMClient
from ai.orchestrator import LegalAssistant
from config import Settings
from rag.context_builder import ContextBuilder
from rag.retrieval_types import RetrievedPassage, RetrievalResponse, SourceReference


class PipelineIntegrationTests(unittest.TestCase):
    def test_request_to_validated_answer(self):
        settings = Settings(api_key='')
        src = SourceReference(
            record_id='civil-00011', law_name='قانون مدنی', article_number='10',
            article_label='ماده 10', legal_status='unverified', requires_review=True,
            source_file='قانون-مدني.pdf', page_start=1,
        )
        passage = RetrievedPassage(
            record_id='civil-00011',
            text='قراردادهای خصوصی نسبت بکسانی که آنرا منعقد نموده‌اند در صورتیکه مخالف صریح قانون نباشد نافذ است.',
            metadata={'law_name': 'قانون مدنی', 'article_number': '10'},
            rank=1, distance=0.1, similarity=0.9, match_type='semantic',
            source_reference=src, ranking_reason='semantic',
        )
        retrieval = RetrievalResponse(
            original_query='قرارداد خصوصی؟',
            normalized_query='قرارداد خصوصی؟',
            mode='auto', effective_mode='semantic',
            passages=[passage], detected_references=[],
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            candidate_count=1, returned_count=1,
            usage=dict(logical_api_requests=1, available_prompt_tokens=8,
                       available_total_tokens=8, usage_complete=True),
            timings=dict(total_retrieval_seconds=0.05),
        )
        retriever = Mock()
        retriever.retrieve.return_value = retrieval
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
            'usage': type('U', (), {'prompt_tokens': 11, 'completion_tokens': 9, 'total_tokens': 20})(),
        })()
        generator = LegalGenerator(settings, LLMClient(settings, api))
        assistant = LegalAssistant(
            settings,
            retriever=retriever,
            context_builder=ContextBuilder(settings),
            generator=generator,
            open_store=False,
        )
        response = assistant.ask('قرارداد خصوصی تحت چه شرایطی اعتبار قانونی دارد؟', allow_live=True)
        self.assertEqual(response.status, 'ANSWERED')
        self.assertEqual(response.cited_source_ids, ['S1'])
        self.assertEqual(response.sources[0].record_id, 'civil-00011')
        self.assertTrue(any('requires_review=true' in item for item in response.warnings))
        self.assertEqual(response.usage.total_logical_api_requests, 2)
        self.assertEqual(response.retrieval_summary.retrieved_record_ids, ['civil-00011'])
        # Ensure generator received application-owned S1 mapping.
        user_payload = json.loads(api.chat_completions.call_args.args[0][1]['content'])
        self.assertEqual(user_payload['available_source_ids'], ['S1'])
        self.assertEqual(user_payload['sources'][0]['record_id'], 'civil-00011')
        assistant.close()

    def test_unknown_citation_in_public_field_rejected(self):
        settings = Settings(api_key='')
        src = SourceReference(record_id='civil-00011', law_name='قانون مدنی', legal_status='unverified',
                              requires_review=True)
        passage = RetrievedPassage(
            record_id='civil-00011', text='متن', metadata={}, rank=1, distance=0.2,
            similarity=0.8, match_type='semantic', source_reference=src, ranking_reason='semantic',
        )
        retriever = Mock()
        retriever.retrieve.return_value = RetrievalResponse(
            original_query='q', normalized_query='q', mode='auto', effective_mode='semantic',
            passages=[passage], detected_references=[], evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            candidate_count=1, returned_count=1,
            usage=dict(logical_api_requests=1, usage_complete=True), timings={},
        )
        api = Mock()
        api.chat_completions.return_value = type('R', (), {
            'model': settings.llm_model,
            'choices': [type('C', (), {'finish_reason': 'stop', 'message': type('M', (), {
                'content': json.dumps({
                    'answer_status': 'clarification_required',
                    'answer': '',
                    'cited_source_ids': [],
                    'limitations': [],
                    'clarification_question': 'منبع [S99] موجود نیست',
                }, ensure_ascii=False)})()})()],
            'usage': type('U', (), {'prompt_tokens': 3, 'completion_tokens': 3, 'total_tokens': 6})(),
        })()
        assistant = LegalAssistant(
            settings,
            retriever=retriever,
            context_builder=ContextBuilder(settings),
            generator=LegalGenerator(settings, LLMClient(settings, api)),
            open_store=False,
        )
        response = assistant.ask('پرسش', allow_live=True)
        self.assertEqual(response.status, 'INVALID_CITATIONS')
        self.assertIsNone(response.answer)
        assistant.close()
