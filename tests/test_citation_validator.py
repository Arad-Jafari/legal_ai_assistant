"""Citation validator tests."""
import unittest
from ai.citation_validator import (
    detect_unambiguous_article_attribution_mismatches,
    extract_citations,
    extract_malformed_citations,
    normalize_source_id,
    validate_citations,
    verification_warnings,
)
from rag.retrieval_types import BuiltContext, ContextBlock, SourceReference


def _context():
    s1 = SourceReference(
        record_id='civil-00011', law_name='قانون مدنی', legal_status='unverified',
        requires_review=True, article_number='10', article_label='ماده ۱۰',
    )
    s2 = SourceReference(
        record_id='civil-00191', law_name='قانون مدنی', legal_status='unverified',
        requires_review=True, article_number='190', article_label='ماده ۱۹۰',
    )
    return BuiltContext(
        original_query='q',
        blocks=[
            ContextBlock('S1', 'civil-00011', 't1', s1, True),
            ContextBlock('S2', 'civil-00191', 't2', s2, True),
            ContextBlock('S3', 'civil-00221', 't3', s2, False, 'budget'),
        ],
        rendered_text='x', included_count=2, omitted_count=1, character_count=1,
        character_budget=100, passage_budget=5, warnings=[], evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
    )


class CitationValidatorTests(unittest.TestCase):
    def test_exact_source_id_normalization(self):
        for token, expected in (
            ('S1', 'S1'), ('s1', 'S1'), ('S۲', 'S2'), ('S01', 'S01'),
            ('[S1]', 'S1'), ('S999', 'S999'), ('Ｓ1', 'S1'),
            ('ｓ۲', 'S2'), ('S٢', 'S2'),
        ):
            with self.subTest(token=token):
                self.assertEqual(normalize_source_id(token), expected)
        self.assertEqual(extract_citations('normal [S1]'), ['S1'])

    def test_unknown_ids_never_alias_known_ids(self):
        for identifier in ('S01', 'S999'):
            with self.subTest(identifier=identifier):
                result = validate_citations(f'answer [{identifier}]', [identifier],
                                            _context(), require_citations=True)
                self.assertFalse(result.valid)
                self.assertIn(identifier, result.answer_citations)
                self.assertTrue(any('Unknown' in error for error in result.errors))

    def test_fullwidth_letters_ascii_brackets_are_consistent(self):
        self.assertEqual(extract_citations('[Ｓ1] [ｓ۲]'), ['S1', 'S2'])
        self.assertTrue(validate_citations('[Ｓ1] [ｓ۲]', ['Ｓ1', 'ｓ۲'],
                                          _context(), require_citations=True).valid)

    def test_malformed_brackets_and_digits_cannot_hide_beside_valid_citation(self):
        for marker in ('［S1］', '［Ｓ１］', '［S1]', '[S1］', '[[S1]]',
                       '[S1]]', '[S1', '[Ｓbad]', '[S 1]', '[S१]', '[S１]'):
            with self.subTest(marker=marker):
                self.assertIsNone(normalize_source_id(marker))
                self.assertTrue(extract_malformed_citations(marker))
                result = validate_citations('valid [S1] plus ' + marker, ['S1'],
                                            _context(), require_citations=True)
                self.assertFalse(result.valid)
                self.assertTrue(any('Malformed' in error for error in result.errors))

    def test_valid_repeated_and_invalid(self):
        context = _context()
        self.assertEqual(extract_citations('متن [S1] و [S2] و [S1]'), ['S1', 'S2'])
        ok = validate_citations('مطابق [S1] دوباره [S1]', ['S1'], context, require_citations=True)
        self.assertTrue(ok.valid)
        self.assertEqual(ok.sources[0].record_id, 'civil-00011')
        missing_inline = validate_citations('بدون ارجاع', ['S1'], context, require_citations=True)
        self.assertFalse(missing_inline.valid)
        self.assertIn('no inline source citations', missing_inline.errors[0])
        missing_declared = validate_citations('مطابق [S1]', [], context, require_citations=True)
        self.assertFalse(missing_declared.valid)
        mismatch = validate_citations('مطابق [S1]', ['S2'], context, require_citations=True)
        self.assertFalse(mismatch.valid)
        unknown = validate_citations('مطابق [S99]', ['S99'], context, require_citations=True)
        self.assertFalse(unknown.valid)
        omitted = validate_citations('مطابق [S3]', ['S3'], context, require_citations=True)
        self.assertTrue(any('omitted context passage' in error for error in omitted.errors))
        empty = validate_citations('بدون ارجاع', [], context, require_citations=True)
        self.assertFalse(empty.valid)
        clarification = validate_citations(None, [], context, require_citations=True, allow_empty=True)
        self.assertTrue(clarification.valid)
        warnings = verification_warnings(ok.sources)
        self.assertTrue(any('مراجع رسمی' in item for item in warnings))
        self.assertTrue(any('legal_status=' in item for item in warnings))
        self.assertTrue(any('requires_review=true' in item for item in warnings))

    def test_unknown_markers_in_public_fields(self):
        context = _context()
        in_clarification = validate_citations(
            None, [], context, require_citations=True, allow_empty=True,
            clarification_question='منبع [S99] موجود نیست؛ کدام قانون؟',
        )
        self.assertFalse(in_clarification.valid)
        self.assertTrue(any('clarification_question' in error for error in in_clarification.errors))
        in_limitations = validate_citations(
            'پاسخ [S1]', ['S1'], context, require_citations=True,
            limitations=['از [S99] استفاده شد'],
        )
        self.assertFalse(in_limitations.valid)
        self.assertTrue(any('limitations' in error for error in in_limitations.errors))


class ArticleAttributionMismatchTests(unittest.TestCase):
    def test_unambiguous_wrong_article_rejected(self):
        context = _context()
        answer = 'مطابق ماده ۲۵۰ قانون مدنی [S1] این حکم اعمال می‌شود.'
        errors = detect_unambiguous_article_attribution_mismatches(answer, context)
        self.assertTrue(errors)
        self.assertTrue(any('article attribution mismatch' in item for item in errors))

    def test_persian_digits_normalized(self):
        context = _context()
        answer = 'بر اساس ماده ۲۵۰ [S1] نتیجه گرفته می‌شود.'
        errors = detect_unambiguous_article_attribution_mismatches(answer, context)
        self.assertTrue(any('ماده 250' in item and 'ماده 10' in item for item in errors))

    def test_correct_attribution_passes(self):
        context = _context()
        answer = 'ماده ۱۰ قانون مدنی [S1] بیان می‌کند که …'
        self.assertEqual(detect_unambiguous_article_attribution_mismatches(answer, context), [])

    def test_legitimate_cross_reference_without_cite_passes(self):
        context = _context()
        answer = (
            'بر اساس ماده ۱۰ قانون مدنی [S1]، در مقایسه با ماده ۲۵۰ قانون مدنی '
            'که در این پاسخ به‌عنوان شاهد اصلی استفاده نشده است، وضعیت متفاوت است.'
        )
        self.assertEqual(detect_unambiguous_article_attribution_mismatches(answer, context), [])

    def test_clause_identifier_not_confused_with_article(self):
        context = _context()
        # بند ۲ should not be treated as the article number; ماده ۱۰ matches S1.
        answer = 'طبق بند ۲ ماده ۱۰ قانون مدنی [S1] این شرط مطرح است.'
        self.assertEqual(detect_unambiguous_article_attribution_mismatches(answer, context), [])

    def test_missing_metadata_article_is_deferred(self):
        src = SourceReference(
            record_id='x', law_name='قانون مدنی', legal_status='unverified',
            requires_review=True, article_number=None, article_label=None,
        )
        context = BuiltContext(
            original_query='q',
            blocks=[ContextBlock('S1', 'x', 't', src, True)],
            rendered_text='x', included_count=1, omitted_count=0, character_count=1,
            character_budget=100, passage_budget=5, warnings=[],
            evidence_status='CANDIDATE_EVIDENCE_AVAILABLE',
        )
        answer = 'ماده ۹۹ قانون مدنی [S1]'
        self.assertEqual(detect_unambiguous_article_attribution_mismatches(answer, context), [])
