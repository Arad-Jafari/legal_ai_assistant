"""Pipeline request/response type tests."""
import unittest
from ai.pipeline_types import AssistantRequest, AssistantResponse, PipelineUsage
from rag.retrieval_types import RetrievalFilters


class PipelineTypesTests(unittest.TestCase):
    def test_request_validation(self):
        ok = AssistantRequest(question='پرسش حقوقی').validated(query_max_chars=100, max_top_k=5)
        self.assertEqual(ok.mode, 'auto')
        with self.assertRaises(ValueError):
            AssistantRequest(question='   ').validated(query_max_chars=100, max_top_k=5)
        with self.assertRaises(ValueError):
            AssistantRequest(question='x' * 10, mode='nope').validated(query_max_chars=100, max_top_k=5)
        with self.assertRaises(ValueError):
            AssistantRequest(question='پرسش', top_k=99).validated(query_max_chars=100, max_top_k=5)
        filtered = AssistantRequest(
            question='پرسش', filters=RetrievalFilters(category='civil'),
        ).validated(query_max_chars=100, max_top_k=5)
        self.assertEqual(filtered.filters.category, 'civil')

    def test_response_serialization(self):
        response = AssistantResponse(
            request_id='r1', status='ANSWERED', question='q', answer='a [S1]',
            cited_source_ids=['S1'], usage=PipelineUsage(total_logical_api_requests=2),
        )
        payload = response.to_dict()
        self.assertEqual(payload['request_id'], 'r1')
        self.assertEqual(payload['usage']['total_logical_api_requests'], 2)
        self.assertIsNone(payload['error'])
