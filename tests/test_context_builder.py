"""Context builder budget and citation tests."""
import unittest
from config import Settings
from rag.context_builder import ContextBuilder
from rag.retrieval_types import RetrievalResponse, RetrievedPassage, SourceReference


def _passage(record_id, text, rank=1):
    return RetrievedPassage(
        record_id=record_id,
        text=text,
        metadata={'law_name': 'قانون مدنی', 'legal_status': 'unverified'},
        rank=rank,
        distance=0.1,
        similarity=0.9,
        match_type='semantic',
        source_reference=SourceReference(
            record_id=record_id, law_name='قانون مدنی', article_number='10',
            article_label='ماده 10', source_file='civil.pdf', page_start=1,
            legal_status='unverified', requires_review=True,
        ),
        ranking_reason='test',
    )


class ContextBuilderTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(api_key='', retrieval_context_max_chars=500, retrieval_max_passages=2)
        self.builder = ContextBuilder(self.settings)

    def test_source_mapping_and_ordering(self):
        response = RetrievalResponse(
            original_query='پرسش', normalized_query='پرسش', mode='semantic', effective_mode='semantic',
            passages=[_passage('a', 'passage-a ' * 5, 1), _passage('b', 'passage-b ' * 5, 2)],
            detected_references=[], evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            candidate_count=2, returned_count=2,
        )
        built = self.builder.build(response)
        self.assertEqual([b.source_id for b in built.blocks], ['S1', 'S2'])
        self.assertEqual([b.record_id for b in built.blocks], ['a', 'b'])
        self.assertIn('[S1]', built.rendered_text)
        self.assertIn('passage-a', built.rendered_text)
        self.assertIn('Legal status: unverified', built.rendered_text)
        self.assertGreaterEqual(built.included_count, 1)

    def test_budget_omission_preserves_complete_passages(self):
        long_text = 'متن حقوقی کامل ' * 40
        response = RetrievalResponse(
            original_query='پرسش', normalized_query='پرسش', mode='semantic', effective_mode='semantic',
            passages=[_passage('a', long_text, 1), _passage('b', long_text, 2)],
            detected_references=[], evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            candidate_count=2, returned_count=2,
        )
        built = self.builder.build(response, max_chars=350, max_passages=2)
        self.assertEqual(built.included_count + built.omitted_count, 2)
        for block in built.blocks:
            if block.included:
                self.assertEqual(block.text, long_text)
            else:
                self.assertIsNotNone(block.omission_reason)
        self.assertNotIn(long_text[:20] + '…', built.rendered_text)

    def test_empty_context(self):
        response = RetrievalResponse(
            original_query='پرسش', normalized_query='پرسش', mode='exact', effective_mode='exact',
            passages=[], detected_references=[], evidence_status='NO_RESULTS',
            candidate_count=0, returned_count=0,
        )
        built = self.builder.build(response)
        self.assertEqual(built.included_count, 0)
        self.assertIn('No complete legal passages', built.rendered_text)
