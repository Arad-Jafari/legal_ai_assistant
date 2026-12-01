"""Pipeline usage aggregation tests."""
import unittest
from unittest.mock import Mock

from ai.generation_types import GenerationResponse, GenerationUsage
from ai.orchestrator import LegalAssistant, _aggregate_usage
from ai.pipeline_types import PipelineUsage
from config import Settings
from rag.retrieval_types import BuiltContext, ContextBlock, RetrievalResponse, SourceReference


class PipelineUsageTests(unittest.TestCase):
    def test_aggregate_embedding_and_generation(self):
        retrieval = RetrievalResponse(
            original_query='q', normalized_query='q', mode='auto', effective_mode='semantic',
            passages=[], detected_references=[], evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            candidate_count=0, returned_count=0,
            usage=dict(logical_api_requests=1, available_prompt_tokens=5, available_total_tokens=5,
                       usage_complete=True, requested_model='qwen/qwen3-embedding-8b',
                       returned_model='qwen/qwen3-embedding-8b'),
        )
        generation = GenerationResponse(
            status='ANSWERED', answer='a', cited_source_ids=[], sources=[],
            usage=GenerationUsage('m', 'm', 10, 4, 14, 1, 0.2, True, 'stop'),
        )
        usage = _aggregate_usage(retrieval, generation)
        self.assertEqual(usage.total_logical_api_requests, 2)
        self.assertEqual(usage.available_embedding_tokens, 5)
        self.assertEqual(usage.available_generation_input_tokens, 10)
        self.assertEqual(usage.available_generation_output_tokens, 4)
        self.assertEqual(usage.available_total_tokens, 19)
        self.assertTrue(usage.usage_complete)
        self.assertEqual(usage.embedding.requested_model, 'qwen/qwen3-embedding-8b')
        self.assertEqual(usage.embedding.returned_model, 'qwen/qwen3-embedding-8b')

    def test_embedding_requested_model_from_config_without_fabricating_returned(self):
        retrieval = RetrievalResponse(
            original_query='q', normalized_query='q', mode='auto', effective_mode='semantic',
            passages=[], detected_references=[], evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            candidate_count=0, returned_count=0,
            usage=dict(logical_api_requests=1, available_prompt_tokens=2, available_total_tokens=2,
                       usage_complete=True),
        )
        usage = _aggregate_usage(
            retrieval, None, configured_embedding_model='qwen/qwen3-embedding-8b',
        )
        self.assertEqual(usage.embedding.requested_model, 'qwen/qwen3-embedding-8b')
        self.assertIsNone(usage.embedding.returned_model)

    def test_zero_network_usage(self):
        usage = _aggregate_usage(
            RetrievalResponse(
                original_query='q', normalized_query='q', mode='exact', effective_mode='exact',
                passages=[], detected_references=[], evidence_status='NO_RESULTS',
                candidate_count=0, returned_count=0,
                usage=dict(logical_api_requests=0, usage_complete=True),
            ),
            GenerationResponse(
                status='INSUFFICIENT_EVIDENCE', answer='x', cited_source_ids=[], sources=[],
                usage=GenerationUsage('m', None, None, None, None, 0, 0.0, False),
            ),
        )
        self.assertEqual(usage.total_logical_api_requests, 0)
        self.assertTrue(usage.usage_complete)

    def test_missing_provider_tokens(self):
        usage = _aggregate_usage(
            RetrievalResponse(
                original_query='q', normalized_query='q', mode='auto', effective_mode='semantic',
                passages=[], detected_references=[], evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
                candidate_count=0, returned_count=0,
                usage=dict(logical_api_requests=1, available_total_tokens=None, usage_complete=False),
            ),
            None,
        )
        self.assertEqual(usage.total_logical_api_requests, 1)
        self.assertFalse(usage.usage_complete)
        self.assertIsNone(usage.available_embedding_tokens)

    def test_consecutive_requests_do_not_sum_prior_usage(self):
        settings = Settings(api_key='')
        retriever = Mock()
        context_builder = Mock()
        generator = Mock()
        src = SourceReference(record_id='civil-00011', legal_status='unverified', requires_review=True)
        context_builder.build.return_value = BuiltContext(
            original_query='q', blocks=[ContextBlock('S1', 'civil-00011', 't', src, True)],
            rendered_text='c', included_count=1, omitted_count=0, character_count=1,
            character_budget=10, passage_budget=5, warnings=[],
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
        )
        retriever.retrieve.return_value = RetrievalResponse(
            original_query='q', normalized_query='q', mode='auto', effective_mode='semantic',
            passages=[], detected_references=[], evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            candidate_count=1, returned_count=1,
            usage=dict(logical_api_requests=1, available_total_tokens=3, usage_complete=True),
            timings={},
        )
        generator.generate.return_value = GenerationResponse(
            status='ANSWERED', answer='a [S1]', cited_source_ids=['S1'], sources=[src],
            usage=GenerationUsage(settings.llm_model, settings.llm_model, 2, 2, 4, 1, 0.1, True, 'stop'),
            available_source_ids=['S1'],
        )
        assistant = LegalAssistant(
            settings, retriever=retriever, context_builder=context_builder, generator=generator, open_store=False,
        )
        first = assistant.ask('یک', allow_live=True)
        second = assistant.ask('دو', allow_live=True)
        self.assertEqual(first.usage.total_logical_api_requests, 2)
        self.assertEqual(second.usage.total_logical_api_requests, 2)
        self.assertIsInstance(first.usage, PipelineUsage)
