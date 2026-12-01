"""Application-owned legal reference formatting and Article 190 completeness helpers."""
from __future__ import annotations

import unittest

from ai.generator import LegalGenerator
from ai.generation_types import GenerationRequest
from ai.legal_references import (
    LEGAL_REFERENCE_HEADING,
    attach_legal_reference_section,
    build_legal_reference_section,
    missing_civil_code_190_conditions,
    strip_model_legal_reference_section,
    to_persian_digits,
)
from ai.prompt_builder import load_system_prompt
from config import load_settings
from rag.retrieval_types import BuiltContext, ContextBlock, SourceReference


def _src(**kwargs) -> SourceReference:
    defaults = dict(
        record_id='rec-1',
        law_name='قانون مدنی',
        article_label='ماده ۱۹۰',
        article_number='190',
        page_start=10,
        legal_status='unverified',
        requires_review=True,
        citation_label='قانون مدنی ماده ۱۹۰',
    )
    defaults.update(kwargs)
    return SourceReference(**defaults)


class LegalReferenceFormattingTests(unittest.TestCase):
    def test_persian_digits(self):
        self.assertEqual(to_persian_digits('190'), '۱۹۰')

    def test_strip_model_appendix(self):
        answer = 'پاسخ حقوقی\nمتن. [S1]\n\nمستندات و مواد قانونی\nقانون جعلی ماده ۹۹۹'
        cleaned = strip_model_legal_reference_section(answer)
        self.assertIn('[S1]', cleaned)
        self.assertNotIn('قانون جعلی', cleaned)
        self.assertNotIn(LEGAL_REFERENCE_HEADING, cleaned)

    def test_build_section_uses_only_available_metadata(self):
        src = _src(article_label='ماده ۱۹۰', page_start=10, page_end=10)
        section = build_legal_reference_section(['S1'], [src])
        self.assertIn(LEGAL_REFERENCE_HEADING, section)
        self.assertIn('قانون مدنی — ماده ۱۹۰ [S1]', section)
        self.assertIn('صفحه منبع: ۱۰', section)
        self.assertNotIn('بند', section)
        self.assertNotIn('تبصره', section)
        self.assertNotIn('فصل', section)

    def test_omit_missing_page_and_hierarchy(self):
        src = _src(article_label='', article_number='10', page_start=None, page_end=None)
        section = build_legal_reference_section(['S2'], [src])
        self.assertIn('ماده ۱۰', section)
        self.assertNotIn('صفحه منبع', section)

    def test_attach_replaces_model_fabricated_appendix(self):
        answer = (
            'پاسخ حقوقی\nشرایط صحت معامله بیان شده است. [S1]\n\n'
            'مستندات و مواد قانونی\nقانون خیالی — فصل ۹۹ — ماده ۹۹۹ — بند ۸'
        )
        attached = attach_legal_reference_section(answer, ['S1'], [_src()])
        self.assertIn('قانون مدنی — ماده ۱۹۰ [S1]', attached)
        self.assertNotIn('قانون خیالی', attached)
        self.assertNotIn('بند ۸', attached)
        self.assertEqual(attached.count(LEGAL_REFERENCE_HEADING), 1)


class CivilCode190CompletenessTests(unittest.TestCase):
    def test_all_four_conditions_detected(self):
        answer = (
            'شرایط اساسی صحت معامله عبارتند از قصد طرفین و رضای آن‌ها، اهلیت طرفین، '
            'موضوع معین که مورد معامله باشد و مشروعیت جهت معامله. [S1]'
        )
        self.assertEqual(missing_civil_code_190_conditions(answer), [])

    def test_missing_mashruiyat_flagged(self):
        answer = 'قصد و رضا، اهلیت و موضوع معین لازم است. [S1]'
        missing = missing_civil_code_190_conditions(answer)
        self.assertIn('مشروعیت جهت معامله', missing)

    def test_keyword_presence_is_not_claimed_as_full_correctness(self):
        # Documented limitation: helper checks surface completeness signals only.
        answer = 'قصد رضا اهلیت موضوع معین مشروعیت جهت معامله [S1]'
        self.assertEqual(missing_civil_code_190_conditions(answer), [])


def _fake_completion(settings, answer_json: str):
    class FakeCompletion:
        content = answer_json
        truncated = False
        finish_reason = 'stop'
        returned_model = settings.llm_model
        requested_model = settings.llm_model
        prompt_tokens = 10
        completion_tokens = 20
        total_tokens = 30
        duration_seconds = 0.01

    class FakeLLM:
        usage = []

        def complete(self, messages):
            return FakeCompletion()

        def close(self):
            return None

    return FakeLLM()


def _single_source_context(src: SourceReference) -> BuiltContext:
    return BuiltContext(
        original_query='ماده ۱۹۰',
        blocks=[ContextBlock(
            source_id='S1', record_id=src.record_id, text='متن ماده',
            source_reference=src, included=True,
        )],
        rendered_text='S1',
        included_count=1,
        omitted_count=0,
        character_count=10,
        character_budget=10000,
        passage_budget=8,
        evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
    )


class GeneratorReferenceIntegrationTests(unittest.TestCase):
    def test_validated_answer_gets_app_owned_appendix(self):
        settings = load_settings()
        generator = LegalGenerator(settings)
        generator.llm = _fake_completion(
            settings,
            '{"answer_status":"answered","answer":"پاسخ حقوقی\\n'
            'شرایط اساسی صحت معامله شامل قصد و رضا، اهلیت، موضوع معین و مشروعیت جهت معامله است. [S1]\\n\\n'
            'مستندات و مواد قانونی\\nقانون جعلی ماده ۹۹۹",'
            '"cited_source_ids":["S1"],"limitations":[],"clarification_question":null}',
        )
        response = generator.generate(GenerationRequest(
            question='ماده ۱۹۰ قانون مدنی را توضیح بده.',
            context=_single_source_context(_src()),
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(response.status, 'ANSWERED')
        self.assertIn('مشروعیت جهت معامله', response.answer)
        self.assertEqual(missing_civil_code_190_conditions(response.answer), [])
        self.assertIn('قانون مدنی — ماده ۱۹۰ [S1]', response.answer)
        self.assertNotIn('قانون جعلی', response.answer)
        self.assertEqual(response.cited_source_ids, ['S1'])

    def test_fabricated_appendix_does_not_launder_invalid_body_citations(self):
        settings = load_settings()
        generator = LegalGenerator(settings)
        generator.llm = _fake_completion(
            settings,
            '{"answer_status":"answered","answer":"ادعای نادرست با [S99]\\n\\n'
            'مستندات و مواد قانونی\\nقانون مدنی — ماده ۱۹۰ [S1]",'
            '"cited_source_ids":["S1"],"limitations":[],"clarification_question":null}',
        )
        response = generator.generate(GenerationRequest(
            question='پرسش',
            context=_single_source_context(_src()),
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(response.status, 'INVALID_CITATIONS')
        self.assertIsNone(response.answer)

    def test_body_article_mismatch_rejected_before_appendix_attach(self):
        settings = load_settings()
        generator = LegalGenerator(settings)
        generator.llm = _fake_completion(
            settings,
            '{"answer_status":"answered","answer":"بر اساس ماده ۲۵۰ قانون مدنی [S1] این حکم برقرار است.",'
            '"cited_source_ids":["S1"],"limitations":[],"clarification_question":null}',
        )
        response = generator.generate(GenerationRequest(
            question='پرسش',
            context=_single_source_context(_src(article_number='10', article_label='ماده ۱۰')),
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(response.status, 'INVALID_CITATIONS')
        self.assertIsNone(response.answer)
        self.assertTrue(any('article attribution mismatch' in err for err in response.validation_errors))

    def test_wrong_article_only_in_fabricated_appendix_still_billable_path(self):
        """Appendix fabrications are stripped; they must not invent body mismatches."""
        settings = load_settings()
        generator = LegalGenerator(settings)
        generator.llm = _fake_completion(
            settings,
            '{"answer_status":"answered","answer":"بر اساس ماده ۱۰ قانون مدنی [S1] حکم مشخص است.\\n\\n'
            'مستندات و مواد قانونی\\nقانون مدنی — ماده ۹۹۹۹ [S1]",'
            '"cited_source_ids":["S1"],"limitations":[],"clarification_question":null}',
        )
        response = generator.generate(GenerationRequest(
            question='پرسش',
            context=_single_source_context(_src(article_number='10', article_label='ماده ۱۰')),
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(response.status, 'ANSWERED')
        self.assertIn('ماده ۱۰', response.answer)
        self.assertNotIn('۹۹۹۹', response.answer)


class SystemPromptV2Tests(unittest.TestCase):
    def test_prompt_identity_and_schema_preserved(self):
        loaded = load_system_prompt(load_settings().llm_system_prompt_path)
        self.assertIn('تکس یار', loaded.text)
        self.assertIn('مستندات و مواد قانونی', loaded.text)
        self.assertIn('answered | partial_evidence | insufficient_evidence | clarification_required', loaded.text)
        self.assertIn('[S1]', loaded.text)
        self.assertIn('وکیل', loaded.text)
        self.assertNotEqual(
            loaded.fingerprint,
            'f28fadd0ba5d5edcbac3fe1512eb2150ddbf24f2a384fb0bfc2bf295b9755cf6',
        )
        # Rollback backup must remain available.
        from pathlib import Path
        backup = Path('prompts/system_prompt.v1_f28fadd0.bak.txt')
        self.assertTrue(backup.is_file())


if __name__ == '__main__':
    unittest.main()
