"""Offline Persian/OCR matching and conservative generation regressions."""
from dataclasses import replace
import json
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock
from config import Settings
from rag.query_processor import normalize_persian_text
from ai.generator import LegalGenerator
from ai.llm_client import LLMClient
from ai.generation_types import GenerationRequest
from ai.prompt_builder import build_chat_messages, load_system_prompt
from tests.test_phase1_generation_reliability import _context


class PersianEvidenceTests(unittest.TestCase):
    def test_presentation_forms_diacritics_and_arabic_letters(self):
        self.assertEqual(normalize_persian_text('ﻣَﻬﺮﻳﻪ'), normalize_persian_text('مهریه'))
        self.assertEqual(normalize_persian_text('عِنْدَالْمُطالَبَه'), normalize_persian_text('عندالمطالبه'))
        self.assertEqual(normalize_persian_text('شركت ١٤٢'), 'شرکت 142')

    def test_context_text_and_instrument_metadata_preserved(self):
        settings = Settings(api_key='')
        context = _context()
        original = context.blocks[0]
        source = replace(original.source_reference, instrument_label='سند خاص', part=1, parts=2,
                         review_flags='OCR requires review')
        context = replace(context, blocks=[replace(original, source_reference=source)])
        built = build_chat_messages('پرسش', context, load_system_prompt(settings.llm_system_prompt_path), max_input_chars=24000)
        payload = json.loads(built.messages[1]['content'])
        self.assertEqual(payload['sources'][0]['text'], original.text)
        self.assertEqual(payload['sources'][0]['instrument_label'], 'سند خاص')
        self.assertEqual(payload['sources'][0]['parts'], 2)
        self.assertIn('OCR', payload['sources'][0]['review_flags'])

    def test_partial_and_absent_evidence_do_not_get_upgraded(self):
        settings = Settings(api_key='', llm_model='gapgpt-deepseek-v4.1-flash')
        api = Mock()
        generator = LegalGenerator(settings, LLMClient(settings, api))
        cases = (
            ('مهریه عندالمطالبه و عندالاستطاعه چه تفاوتی دارند؟', 'partial_evidence', 'بخش مستند [S1]', ['S1'], 'PARTIAL_EVIDENCE'),
            ('مسئولیت مدیرعامل چیست؟', 'partial_evidence', 'بخش مستند [S1]', ['S1'], 'PARTIAL_EVIDENCE'),
            ('نرخ مالیات ارزش افزوده چیست؟', 'insufficient_evidence', None, [], 'INSUFFICIENT_EVIDENCE'),
            ('موضوع کاملاً نامرتبط', 'insufficient_evidence', None, [], 'INSUFFICIENT_EVIDENCE'),
        )
        for question, status, answer, ids, expected in cases:
            content = json.dumps(dict(answer_status=status, answer=answer, cited_source_ids=ids,
                                      limitations=['بخش دیگر مستند کافی ندارد'], clarification_question=None))
            api.chat_completions.return_value = NS(model=settings.llm_model, usage=None,
                choices=[NS(finish_reason='stop', message=NS(content=content))])
            result = generator.generate(GenerationRequest(question=question, context=_context(),
                evidence_status='CANDIDATE_EVIDENCE_AVAILABLE', allow_generation=True))
            self.assertEqual(result.status, expected)
            self.assertEqual(result.cited_source_ids, ids)

    def test_no_passages_skips_paid_generation(self):
        settings = Settings(api_key='')
        api = Mock()
        generator = LegalGenerator(settings, LLMClient(settings, api))
        context = replace(_context(), blocks=[], included_count=0)
        result = generator.generate(GenerationRequest(question='پرسش', context=context,
            evidence_status='NO_RESULTS', allow_generation=True))
        self.assertEqual(result.status, 'INSUFFICIENT_EVIDENCE')
        api.chat_completions.assert_not_called()
