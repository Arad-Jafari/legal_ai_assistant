"""User-facing warning consolidation tests."""
import unittest

from ai.orchestrator import consolidate_user_warnings


class WarningConsolidationTests(unittest.TestCase):
    def test_deduplicates_legal_disclaimer(self):
        warnings = [
            'اعتبار، کامل بودن و آخرین اصلاحات منابع باید با مراجع رسمی بررسی شود.',
            "civil-00011 legal_status='unverified'",
            'civil-00011 requires_review=true',
            'این پاسخ بر اساس متون حقوقی موجود در پایگاه دانش تهیه شده است. '
            'اعتبار، کامل بودن و آخرین اصلاحات منابع باید با مراجع رسمی بررسی شود.',
            "civil-00012 legal_status='unverified'",
        ]
        out = consolidate_user_warnings(warnings, cited_record_ids=['civil-00011'])
        self.assertEqual(
            sum(1 for item in out if 'مراجع رسمی' in item),
            1,
        )
        self.assertTrue(any('civil-00011' in item for item in out))
        self.assertFalse(any('civil-00012' in item for item in out))

    def test_preserves_non_verification_warnings(self):
        out = consolidate_user_warnings(['custom diagnostic'], cited_record_ids=[])
        self.assertEqual(out, ['custom diagnostic'])
