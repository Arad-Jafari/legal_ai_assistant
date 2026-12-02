"""Phase 1 regression: citation consistency and thinking-model generation outcomes."""
from __future__ import annotations

import json
import unittest
from unittest.mock import Mock

from ai.citation_validator import extract_citations, normalize_source_id, validate_citations
from ai.generator import LegalGenerator
from ai.generation_types import GenerationRequest
from ai.llm_client import LLMClient
from ai.prompt_builder import build_chat_messages, load_system_prompt
from ai.response_parser import parse_model_answer
from config import Settings
from rag.retrieval_types import BuiltContext, ContextBlock, SourceReference


def _src(record_id: str, article: str = '10') -> SourceReference:
    return SourceReference(
        record_id=record_id,
        law_name='قانون مدنی',
        article_number=article,
        article_label=f'ماده {article}',
        legal_status='unverified',
        requires_review=True,
    )


def _context(*, multi: bool = False) -> BuiltContext:
    blocks = [
        ContextBlock('S1', 'civil-00011', 'متن ماده ۱۰ قراردادهای خصوصی', _src('civil-00011', '10'), True),
    ]
    if multi:
        blocks.append(
            ContextBlock('S2', 'civil-00191', 'متن ماده ۱۹۰ شرایط اساسی صحت معامله', _src('civil-00191', '190'), True),
        )
    return BuiltContext(
        original_query='پرسش',
        blocks=blocks,
        rendered_text='ctx',
        included_count=len(blocks),
        omitted_count=0,
        character_count=3,
        character_budget=1000,
        passage_budget=5,
        warnings=[],
        evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
    )


def _mock_chat(api: Mock, *, content: str, finish_reason: str = 'stop', completion_tokens: int = 64,
               reasoning: str | None = None):
    message = type('M', (), {'content': content, 'reasoning_content': reasoning})()
    api.chat_completions.return_value = type('R', (), {
        'model': Settings(api_key='').llm_model,
        'choices': [type('C', (), {'finish_reason': finish_reason, 'message': message})()],
        'usage': type('U', (), {
            'prompt_tokens': 100,
            'completion_tokens': completion_tokens,
            'total_tokens': 100 + completion_tokens,
        })(),
    })()


class CitationConsistencyRegressionTests(unittest.TestCase):
    def test_duplicates_order_and_whitespace(self):
        result = validate_citations('متن [ S1 ] و [S2] و [S1]', [' S2 ', 'S1', 'S1'],
                                    _context(multi=True), require_citations=True)
        self.assertTrue(result.valid, result.errors)

    def test_no_aliasing_or_hidden_malformed_ids(self):
        for marker in ('[S01]', '[S99]', '[S 1]', '[Ｓbad]'):
            result = validate_citations(f'متن [S1] {marker}', ['S1'], _context(), require_citations=True)
            self.assertFalse(result.valid, marker)

    def test_missing_and_unused_declared_ids(self):
        for answer, ids in (('متن [S1] [S2]', ['S1']), ('متن [S1]', ['S1', 'S2'])):
            self.assertFalse(validate_citations(answer, ids, _context(multi=True), require_citations=True).valid)

    def test_valid_answer_matching_s1(self):
        context = _context()
        answer = 'قرارداد خصوصی در صورت عدم مخالفت صریح قانون نافذ است. [S1]'
        result = validate_citations(answer, ['S1'], context, require_citations=True)
        self.assertTrue(result.valid)
        self.assertEqual(result.answer_citations, ['S1'])
        self.assertEqual(result.declared_citations, ['S1'])

    def test_multiple_citations_s1_s2(self):
        context = _context(multi=True)
        answer = 'شرط اول در ماده ۱۰ آمده است. [S1]\nشرط دوم در ماده ۱۹۰ آمده است. [S2]'
        result = validate_citations(answer, ['S1', 'S2'], context, require_citations=True)
        self.assertTrue(result.valid)
        self.assertEqual(result.answer_citations, ['S1', 'S2'])
        self.assertEqual(set(result.declared_citations), {'S1', 'S2'})

    def test_mismatched_inline_and_declared_ids(self):
        context = _context(multi=True)
        result = validate_citations('متن حقوقی [S1]', ['S2'], context, require_citations=True)
        self.assertFalse(result.valid)
        self.assertTrue(any('Mismatch' in error for error in result.errors))

    def test_unknown_citation_ids(self):
        context = _context()
        result = validate_citations('ادعای ساختگی [S99]', ['S99'], context, require_citations=True)
        self.assertFalse(result.valid)
        self.assertTrue(any('Unknown source identifier' in error for error in result.errors))

    def test_empty_citations(self):
        context = _context()
        result = validate_citations('پاسخ بدون ارجاع', [], context, require_citations=True)
        self.assertFalse(result.valid)
        self.assertTrue(any('no inline source citations' in error for error in result.errors))

    def test_safe_id_normalization_does_not_invent_or_drop(self):
        self.assertEqual(normalize_source_id('s1'), 'S1')
        self.assertEqual(normalize_source_id('[S۱]'), 'S1')
        self.assertEqual(extract_citations('متن [s1] و [S۲]'), ['S1', 'S2'])
        context = _context(multi=True)
        # Formatting-only normalize still requires exact set match after normalize.
        ok = validate_citations('مطابق [s1] و [S۲]', ['S1', 's2'], context, require_citations=True)
        self.assertTrue(ok.valid)
        # Still reject when sets differ after normalize.
        bad = validate_citations('مطابق [s1]', ['S2'], context, require_citations=True)
        self.assertFalse(bad.valid)


class ThinkingModelGenerationRegressionTests(unittest.TestCase):
    def test_mocked_mehrieh_ceo_and_vat_scenarios(self):
        # Contract tests above are not evidence of live benchmark success.
        # These fixtures exercise generation/validation with supplied evidence only.
        for question, article, law, passage in (
            ('زن از چه زمانی مالک مهریه می‌شود؟', '1082', 'قانون مدنی',
             'به مجرد عقد زن مالک مهر می‌شود و می‌تواند هر نوع تصرفی که بخواهد در آن بنماید.'),
            ('مسئولیت مدیرعامل شرکت چیست؟', '142', 'قانون تجارت',
             'مدیران و مدیرعامل شرکت در مقابل شرکت و اشخاص ثالث نسبت به تخلف مسئول هستند.'),
        ):
            context = _context()
            from dataclasses import replace
            source = replace(_src('fixture', article), law_name=law)
            context = replace(context, blocks=[ContextBlock('S1', 'fixture', passage, source, True)])
            payload = dict(answer_status='answered', answer=passage + ' [S1]',
                           cited_source_ids=['S1'], limitations=[], clarification_question=None)
            _mock_chat(self.api, content=json.dumps(payload, ensure_ascii=False))
            result = self.generator.generate(GenerationRequest(
                question=question, context=context, evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
                allow_generation=True))
            self.assertEqual(result.status, 'ANSWERED')
        payload = dict(answer_status='insufficient_evidence', answer=None,
                       cited_source_ids=[], limitations=[], clarification_question=None)
        _mock_chat(self.api, content=json.dumps(payload))
        result = self.generator.generate(GenerationRequest(
            question='نرخ مالیات بر ارزش افزوده چیست؟', context=_context(),
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE', allow_generation=True))
        self.assertEqual(result.status, 'INSUFFICIENT_EVIDENCE')

    def test_empty_reasoning_exhaustion_is_provider_failure(self):
        _mock_chat(self.api, content='', reasoning='private reasoning', finish_reason='length')
        response = self.generator.generate(GenerationRequest(
            question='مسئولیت مدیرعامل چیست؟', context=_context(),
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE', allow_generation=True))
        self.assertEqual(response.status, 'PROVIDER_ERROR')
        self.assertIsNone(response.answer)
        self.assertTrue(self.llm.usage[-1]['reasoning_present'])

    def test_valid_json_still_rejected_when_length(self):
        payload = dict(answer_status='answered', answer='پاسخ [S1]', cited_source_ids=['S1'],
                       limitations=[], clarification_question=None)
        _mock_chat(self.api, content=json.dumps(payload), finish_reason='length')
        response = self.generator.generate(GenerationRequest(
            question='مسئولیت مدیرعامل چیست؟', context=_context(),
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE', allow_generation=True))
        self.assertEqual(response.status, 'INCOMPLETE_GENERATION')
        self.assertIsNone(response.answer)

    def test_budget_and_reasoning_usage(self):
        from types import SimpleNamespace
        _mock_chat(self.api, content='{}')
        self.api.chat_completions.return_value.usage.completion_tokens_details = SimpleNamespace(reasoning_tokens=42)
        self.llm.complete([{'role': 'user', 'content': 'test'}])
        self.assertEqual(self.api.chat_completions.call_args.kwargs['max_tokens'], self.settings.llm_max_output_tokens)
        self.assertEqual(self.llm.usage[-1]['reasoning_tokens'], 42)
        self.assertEqual(self.llm.usage[-1]['prompt_characters'], 4)

    def setUp(self):
        self.settings = Settings(api_key='')
        self.api = Mock()
        self.llm = LLMClient(self.settings, self.api)
        self.generator = LegalGenerator(self.settings, self.llm)

    def test_incomplete_json_from_length_finish(self):
        truncated = (
            '{"answer_status":"answered","answer":"پاسخ ناقص [S1]",'
            '"cited_source_ids":["S1"],"limitations":['
        )
        _mock_chat(self.api, content=truncated, finish_reason='length', completion_tokens=4096)
        response = self.generator.generate(GenerationRequest(
            question='پرسش',
            context=_context(),
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(response.status, 'INCOMPLETE_GENERATION')
        self.assertIsNone(response.answer)
        self.assertEqual(response.finish_reason, 'length')

    def test_valid_completed_json_with_thinking_trace(self):
        payload = {
            'answer_status': 'answered',
            'answer': 'قرارداد خصوصی در صورت عدم مخالفت صریح قانون نافذ است. [S1]',
            'cited_source_ids': ['S1'],
            'limitations': ['نیاز به بررسی رسمی'],
            'clarification_question': None,
        }
        _mock_chat(
            self.api,
            content=json.dumps(payload, ensure_ascii=False),
            finish_reason='stop',
            reasoning='internal scratch that must not leak into answer',
            completion_tokens=220,
        )
        response = self.generator.generate(GenerationRequest(
            question='قرارداد خصوصی تحت چه شرایطی اعتبار قانونی دارد؟',
            context=_context(),
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(response.status, 'ANSWERED')
        self.assertEqual(response.cited_source_ids, ['S1'])
        self.assertIn('[S1]', response.answer or '')
        self.assertEqual(response.finish_reason, 'stop')

    def test_insufficient_evidence_behavior(self):
        payload = {
            'answer_status': 'insufficient_evidence',
            'answer': 'بر اساس منابع حقوقی موجود، اطلاعات کافی برای پاسخ قطعی به این سؤال در دسترس نیست.',
            'cited_source_ids': [],
            'limitations': ['موضوع در شواهد موجود پوشش داده نشده است.'],
            'clarification_question': None,
        }
        _mock_chat(self.api, content=json.dumps(payload, ensure_ascii=False), finish_reason='stop')
        response = self.generator.generate(GenerationRequest(
            question='پرسش خارج از دامنه شواهد',
            context=_context(),
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(response.status, 'INSUFFICIENT_EVIDENCE')
        self.assertEqual(response.cited_source_ids, [])
        self.assertFalse(response.validation_errors)

    def test_generator_rejects_mismatch_and_unknown(self):
        mismatch = {
            'answer_status': 'answered',
            'answer': 'متن با ارجاع [S1]',
            'cited_source_ids': ['S2'],
            'limitations': [],
            'clarification_question': None,
        }
        _mock_chat(self.api, content=json.dumps(mismatch, ensure_ascii=False))
        rejected = self.generator.generate(GenerationRequest(
            question='پرسش',
            context=_context(multi=True),
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(rejected.status, 'INVALID_CITATIONS')
        self.assertIsNone(rejected.answer)

        unknown = dict(mismatch, answer='متن [S99]', cited_source_ids=['S99'])
        _mock_chat(self.api, content=json.dumps(unknown, ensure_ascii=False))
        rejected_unknown = self.generator.generate(GenerationRequest(
            question='پرسش',
            context=_context(),
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
            allow_generation=True,
        ))
        self.assertEqual(rejected_unknown.status, 'INVALID_CITATIONS')

    def test_parser_normalizes_declared_ids(self):
        parsed = parse_model_answer(json.dumps({
            'answer_status': 'answered',
            'answer': 'پاسخ [S1]',
            'cited_source_ids': ['s1'],
            'limitations': [],
            'clarification_question': None,
        }, ensure_ascii=False))
        self.assertEqual(parsed.cited_source_ids, ['S1'])

    def test_prompt_payload_is_compact_and_citation_strict(self):
        settings = Settings(api_key='')
        prompt = load_system_prompt(settings.llm_system_prompt_path)
        built = build_chat_messages(
            'قرارداد خصوصی؟',
            _context(multi=True),
            prompt,
            max_input_chars=50000,
        )
        user = built.messages[1]['content']
        self.assertNotIn('\n  "', user)
        self.assertIn('"omitted_source_ids"', user)
        self.assertIn('cited_source_ids must equal exactly', user)
        self.assertIn('available_source_ids', prompt.text)
        self.assertIn('cited_source_ids باید دقیقاً همان مجموعه', prompt.text)


if __name__ == '__main__':
    unittest.main()
