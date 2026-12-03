"""Offline contract fixtures for the eight final-presentation questions.

Mock completions verify prompt wiring and local validation only; they are not
evidence of live model behavior or independent legal review.
"""
import json
from functools import lru_cache
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

from ai.generation_types import GenerationRequest
from ai.generator import LegalGenerator
from ai.llm_client import LLMClient
from config import ROOT, Settings
from rag.retrieval_types import BuiltContext, ContextBlock, SourceReference


@lru_cache(maxsize=1)
def _corpus_records():
    path = ROOT / 'data/processed/legal_rag_all.jsonl'
    with path.open(encoding='utf-8') as stream:
        return {record['id']: record for record in map(json.loads, stream)}


QUESTIONS = (
    'من با یک نفر دعوا کردم. چطور ازش شکایت کنم؟',
    'ضرب و جرح یا درگیری فیزیکی چه مسئولیت قانونی دارد؟',
    'تفاوت عقد لازم و عقد جایز چیست؟',
    'شرایط صحت یک قرارداد طبق قانون مدنی چیست؟',
    'مسئولیت مدیرعامل در قبال بدهی‌های شرکت چیست؟',
    'تفاوت فسخ قرارداد و اقاله چیست؟',
    'اگر یکی از طرفین قرارداد به تعهدات خود عمل نکند، طرف مقابل چه حقوقی دارد؟',
    'چه اشخاصی طبق قانون مشمول مالیات بر درآمد هستند؟',
)


def _block(source_id, record_id):
    record = _corpus_records()[record_id]
    metadata = record['metadata']
    return ContextBlock(
        source_id=source_id,
        record_id=record_id,
        text=record['text'],
        source_reference=SourceReference(
            record_id=record_id,
            law_name=metadata.get('law_name'),
            instrument_label=metadata.get('instrument_label'),
            article_number=metadata.get('article_number'),
            article_label=metadata.get('article_label'),
            page_start=metadata.get('page_start'),
            page_end=metadata.get('page_end'),
            source_file=metadata.get('source_file'),
            source_url=metadata.get('source_url'),
            source_version=metadata.get('source_version'),
            legal_status=metadata.get('legal_status'),
            requires_review=metadata.get('requires_review'),
            review_flags=metadata.get('review_flags'),
            citation_label=metadata.get('citation_label'),
            category=metadata.get('category'),
            record_kind=metadata.get('record_kind'),
            part=metadata.get('part'),
            parts=metadata.get('parts'),
        ),
        included=True,
    )


def _context(question, *blocks, evidence_status='CANDIDATE_EVIDENCE_AVAILABLE'):
    return BuiltContext(
        original_query=question,
        blocks=list(blocks),
        rendered_text='',
        included_count=len(blocks),
        omitted_count=0,
        character_count=sum(len(block.text) for block in blocks),
        character_budget=16000,
        passage_budget=5,
        evidence_status=evidence_status,
    )


def _mock_completion(api, answer_status, answer, cited, limitations):
    payload = {
        'answer_status': answer_status,
        'answer': answer,
        'cited_source_ids': cited,
        'limitations': limitations,
        'clarification_question': None,
    }
    api.chat_completions.return_value = NS(
        model='qwen3.6-35b-a3b',
        usage=None,
        choices=[NS(finish_reason='stop', message=NS(content=json.dumps(payload, ensure_ascii=False)))],
    )


class FinalPresentationAnsweringTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(api_key='')
        self.api = Mock()
        self.generator = LegalGenerator(self.settings, LLMClient(self.settings, self.api))

    def _generate(self, question, context):
        return self.generator.generate(GenerationRequest(
            question=question,
            context=context,
            evidence_status=context.evidence_status,
            allow_generation=True,
        ))

    def test_conflict_questions_disclose_corpus_gap_and_clarify_ambiguous_intent(self):
        question = QUESTIONS[0]
        result = self._generate(question, _context(question, evidence_status='NO_RESULTS'))
        self.assertEqual(result.status, 'CLARIFICATION_REQUIRED')
        self.assertIn('درگیری فیزیکی، تهدید یا توهین، یا اختلاف مدنی/مالی', result.clarification_question)
        self.assertTrue(any('آیین دادرسی کیفری' in item for item in result.limitations))

        question = QUESTIONS[1]
        result = self._generate(question, _context(question, evidence_status='NO_RESULTS'))
        self.assertEqual(result.status, 'INSUFFICIENT_EVIDENCE')
        self.assertTrue(any('آیین دادرسی کیفری' in item for item in result.limitations))
        self.api.chat_completions.assert_not_called()

    def test_contract_type_and_validity_answers_keep_supported_citations(self):
        question = QUESTIONS[2]
        context = _context(
            question,
            _block('S1', 'civil-00186'),
            _block('S2', 'civil-00187'),
        )
        _mock_completion(
            self.api, 'answered',
            'عقد لازم عقدی است که هیچ‌یک از طرفین حق فسخ ندارد مگر در موارد معین. [S1] '
            'عقد جایز عقدی است که هر یک از طرفین بتواند آن را فسخ کند. [S2]',
            ['S1', 'S2'], [],
        )
        result = self._generate(question, context)
        self.assertEqual(result.status, 'ANSWERED')
        self.assertEqual(result.cited_source_ids, ['S1', 'S2'])

        question = QUESTIONS[3]
        context = _context(
            question,
            _block('S1', 'civil-00191'),
        )
        _mock_completion(
            self.api, 'partial_evidence',
            'چهار مورد خوانای این شاهد عبارت‌اند از قصد و رضای طرفین، اهلیت طرفین، '
            'موضوع معین معامله و مشروعیت جهت معامله. [S1]',
            ['S1'], ['ابتدای متن ماده آسیب‌دیده است و اعتبار روزآمد منبع مستقلاً تأیید نشده است.'],
        )
        result = self._generate(question, context)
        self.assertEqual(result.status, 'PARTIAL_EVIDENCE')
        self.assertEqual(result.cited_source_ids, ['S1'])
        self.assertTrue(result.warnings or result.limitations)

    def test_partial_company_and_contract_answers_name_missing_case_facts(self):
        question = QUESTIONS[4]
        context = _context(
            question,
            _block('S1', 'commerce-00163'),
        )
        _mock_completion(
            self.api, 'partial_evidence',
            'این شاهد مسئولیت مدیران و مدیرعامل در برابر شرکت و اشخاص ثالث را در فرض تخلف از '
            'قانون، اساسنامه یا مصوبات مجمع مطرح می‌کند. [S1] از این شاهد به‌تنهایی نمی‌توان '
            'درباره مسئولیت شخصی در قبال هر بدهی شرکت نتیجه‌گیری کرد. [S1]',
            ['S1'],
            ['نوع شرکت، مبنای بدهی و رفتار منتسب به مدیرعامل برای بررسی مورد مشخص لازم است؛ '
             'اعتبار روزآمد منبع مستقلاً تأیید نشده است.'],
        )
        result = self._generate(question, context)
        self.assertEqual(result.status, 'PARTIAL_EVIDENCE')
        self.assertEqual(result.cited_source_ids, ['S1'])
        self.assertIn('نوع شرکت', result.limitations[0])

        question = QUESTIONS[5]
        context = _context(
            question,
            _block('S1', 'civil-00285'),
            _block('S2', 'civil-00451'),
        )
        _mock_completion(
            self.api, 'partial_evidence',
            'در این شاهد، اقاله با تراضی طرفین پس از معامله انجام می‌شود. [S1] '
            'شاهد دیگر می‌گوید فسخ با لفظ یا فعلی حاصل می‌شود که بر آن دلالت کند. [S2]',
            ['S1', 'S2'], ['این شواهد به‌تنهایی همه موارد و آثار فسخ یا اقاله را روشن نمی‌کنند.'],
        )
        result = self._generate(question, context)
        self.assertEqual(result.status, 'PARTIAL_EVIDENCE')
        self.assertEqual(result.cited_source_ids, ['S1', 'S2'])

    def test_breach_and_income_tax_answers_are_limited_to_retrieved_text(self):
        question = QUESTIONS[6]
        context = _context(
            question,
            _block('S1', 'civil-00228'),
        )
        _mock_completion(
            self.api, 'partial_evidence',
            'شاهد موجود مطالبه خسارت را در صورت تعیین مهلت به انقضای آن وابسته می‌کند؛ '
            'اگر مهلتی تعیین نشده باشد، اختیار زمان انجام و اثبات مطالبه تعهد را ذکر می‌کند. [S1]',
            ['S1'], ['بخشی از متن ماده آسیب‌دیده است؛ قرارداد و اوضاع پرونده بررسی نشده‌اند.'],
        )
        result = self._generate(question, context)
        self.assertEqual(result.status, 'PARTIAL_EVIDENCE')
        self.assertEqual(result.cited_source_ids, ['S1'])

        question = QUESTIONS[7]
        context = _context(
            question,
            _block('S1', 'tax-00001'),
        )
        _mock_completion(
            self.api, 'partial_evidence',
            'این نسخه از منبع، مالکان اموال یا املاک واقع در ایران، اشخاص حقیقی ایرانی مقیم ایران، '
            'اشخاص حقیقی ایرانی مقیم خارج، اشخاص حقوقی ایرانی و اشخاص غیرایرانی با درآمد ایران را '
            'در گروه‌های مشمول ذکر می‌کند. [S1]',
            ['S1'], ['منبع دارای یادداشت اصلاحات است و اعتبار جاری آن مستقلاً تأیید نشده است.'],
        )
        result = self._generate(question, context)
        self.assertEqual(result.status, 'PARTIAL_EVIDENCE')
        self.assertEqual(result.cited_source_ids, ['S1'])


if __name__ == '__main__':
    unittest.main()
