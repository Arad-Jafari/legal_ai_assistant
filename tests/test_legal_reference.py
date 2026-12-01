"""Exact reference extraction and index lookup tests."""
import unittest
from rag.legal_reference import ExactReferenceIndex, extract_legal_references
from rag.retrieval_types import LegalReference, RetrievalFilters


def _row(record_id, article, law, instrument=None, category='civil', label=None, part=1):
    meta = dict(
        law_name=law, instrument_label=instrument or law, category=category,
        article_number=str(article), article_label=label or f'ماده {article}', part=part, parts=1,
        legal_status='unverified',
    )
    import json
    return dict(
        document=f'{law}\n{meta["article_label"]}\ntext',
        metadata={**{k: v for k, v in meta.items() if isinstance(v, (str, int, bool))},
                  '_ingest_original_metadata': json.dumps(meta, ensure_ascii=False)},
    )


class LegalReferenceTests(unittest.TestCase):
    def test_civil_tax_constitution_extraction(self):
        refs = extract_legal_references('ماده ۱۰ قانون مدنی')
        self.assertEqual(refs[0].article_number, '10')
        self.assertEqual(refs[0].law_name, 'قانون مدنی')
        refs = extract_legal_references('ماده 1 قانون مالیات‌های مستقیم')
        self.assertEqual(refs[0].category, 'tax')
        refs = extract_legal_references('اصل ۲۲ قانون اساسی')
        self.assertEqual(refs[0].reference_kind, 'اصل')
        self.assertEqual(refs[0].article_number, '22')
        refs = extract_legal_references('اصل بیست و دوم قانون اساسی')
        self.assertEqual(refs[0].article_number, '22')

    def test_multiple_and_ambiguous(self):
        refs = extract_legal_references('مواد ۱۰ و ۱۹۰ قانون مدنی')
        self.assertEqual({r.article_number for r in refs}, {'10', '190'})
        refs = extract_legal_references('ماده ۱')
        self.assertTrue(refs[0].ambiguous)
        self.assertIsNone(refs[0].law_name)

    def test_non_article_numbers_ignored(self):
        self.assertEqual(extract_legal_references('در سال 1400 چه شد؟'), [])
        self.assertEqual(extract_legal_references('پرداخت 1000 ریال'), [])

    def test_index_lookup_and_ambiguity(self):
        rows = {
            'civil-00011': _row('civil-00011', 10, 'قانون مدنی'),
            'tax-00001': _row('tax-00001', 1, 'قانون مالیات‌های مستقیم', category='tax'),
            'commerce-00002': _row('commerce-00002', 1, 'قانون تجارت', category='commerce'),
            'commerce-00022': _row('commerce-00022', 1, 'قانون تجارت',
                                   instrument='لایحه قانونی اصلاح قسمتی از قانون تجارت (بخش الحاقی 1347)',
                                   category='commerce'),
            'constitution-00030': _row('constitution-00030', 22, 'قانون اساسی جمهوری اسلامی ایران',
                                       category='constitution', label='اصل بیست و دوم'),
            'social-00004': _row('social-00004', 2, 'مجموعه قوانین و مقررات تأمین اجتماعی',
                                 instrument='قانون تأمین اجتماعی', category='social'),
        }
        index = ExactReferenceIndex.from_store_records(rows)
        exact = index.lookup(LegalReference('ماده 10 قانون مدنی', '10', 'ماده', 'قانون مدنی'))
        self.assertEqual(exact['status'], 'exact')
        self.assertEqual(exact['matches'][0].record_id, 'civil-00011')
        ambiguous = index.lookup(LegalReference('ماده 1', '1', 'ماده', None))
        self.assertEqual(ambiguous['status'], 'ambiguous')
        self.assertGreaterEqual(len(ambiguous['matches']), 2)
        commerce = index.lookup(LegalReference('ماده 1 قانون تجارت', '1', 'ماده', 'قانون تجارت'))
        self.assertEqual(commerce['status'], 'ambiguous')
        missing = index.lookup(LegalReference('ماده 9999 قانون مدنی', '9999', 'ماده', 'قانون مدنی'))
        self.assertEqual(missing['status'], 'missing')
        social = index.lookup(LegalReference('ماده 2 قانون تأمین اجتماعی', '2', 'ماده', 'قانون تأمین اجتماعی'))
        self.assertEqual(social['status'], 'exact')
        self.assertEqual(social['matches'][0].record_id, 'social-00004')
        filtered = index.lookup(
            LegalReference('ماده 1', '1', 'ماده', None),
            RetrievalFilters(category='tax'),
        )
        self.assertEqual(filtered['status'], 'exact')
        self.assertEqual(filtered['matches'][0].record_id, 'tax-00001')
