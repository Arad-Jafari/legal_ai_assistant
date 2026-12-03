"""Physical HTTP attempt reservations include retries and fallback costs."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest

import httpx
from openai import OpenAI

from ai.api_client import ProviderError
from config import Settings
from scripts.run_presentation_live import BoundedAPI, BudgetExceeded, MODEL, SpendingLedger, snapshot_store, model_identity_failed, completed_case_ids


class PresentationBudgetTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / 'ledger.json'
        self.rates = {MODEL: {'input': .15, 'output': .6},
                      'gemini-embedding-001': {'input': .15, 'output': .15}}

    def request(self):
        return httpx.Request('POST', 'https://api.gapgpt.ir/v1/chat/completions',
                             json=dict(model=MODEL, max_tokens=1500, messages=[]))

    def test_refuses_attempt_before_cap_and_keeps_failed_attempt_reservation(self):
        ledger = SpendingLedger(self.path, self.rates, cap='.003')
        ledger.reserve(self.request())
        with self.assertRaises(BudgetExceeded):
            ledger.reserve(self.request())
        self.assertEqual(len(ledger.attempts), 1)
        self.assertLessEqual(ledger.accounted, ledger.cap)

    def test_usage_settlement_releases_only_confirmed_unused_reservation(self):
        ledger = SpendingLedger(self.path, self.rates)
        request = self.request()
        ledger.reserve(request)
        reserved = ledger.accounted
        ledger.settle(httpx.Response(200, request=request,
                                    json={'usage': {'prompt_tokens': 100, 'completion_tokens': 50}}))
        self.assertLess(ledger.accounted, reserved)
        self.assertEqual(float(ledger.accounted), .000045)
        self.assertNotIn('messages', self.path.read_text())

    def test_missing_usage_retains_full_reservation_and_rerun_is_rejected(self):
        ledger = SpendingLedger(self.path, self.rates)
        request = self.request()
        ledger.reserve(request)
        reserved = ledger.accounted
        ledger.settle(httpx.Response(200, request=request, json={}))
        self.assertEqual(ledger.accounted, reserved)
        with self.assertRaises(ValueError):
            SpendingLedger(self.path, self.rates)

    def test_unexpected_host_or_model_never_dispatches(self):
        ledger = SpendingLedger(self.path, self.rates)
        with self.assertRaises(BudgetExceeded):
            ledger.reserve(httpx.Request('POST', 'https://example.com/v1/embeddings',
                                         json={'model': 'gemini-embedding-001'}))
        self.assertEqual(ledger.attempts, [])

    def test_only_documented_hosted_alias_is_accepted(self):
        self.assertFalse(model_identity_failed([{'returned_model': 'deepseek-ai/DeepSeek-V4.1-Flash'}]))
        self.assertTrue(model_identity_failed([{'returned_model': 'deepseek-ai/DeepSeek-V4.1-Pro'}]))
        self.assertFalse(model_identity_failed([{'returned_model': MODEL}]))

    def test_resume_retains_unresolved_reservations_and_cap(self):
        ledger = SpendingLedger(self.path, self.rates)
        ledger.reserve(self.request())
        prior = ledger.accounted
        resumed = SpendingLedger(self.path, self.rates, resume=True)
        self.assertEqual(resumed.accounted, prior)
        self.assertIsNone(resumed.attempts[0]['usage'])
        with self.assertRaises(ValueError):
            SpendingLedger(self.path, self.rates, cap='.20', resume=True)

    def test_resume_does_not_repeat_completed_retrieval_or_claim_generation(self):
        rows = [dict(id='Q01', benchmark_executed=True, retrieved_passages=[{'record_id': 'real'}]),
                dict(id='Q02', benchmark_executed=False, retrieval_executed=True, retrieved_passages=[])]
        self.assertEqual(completed_case_ids(rows, retrieval_only=True), {'Q01', 'Q02'})
        self.assertEqual(completed_case_ids(rows, retrieval_only=False), {'Q01'})

    def test_sdk_retry_and_json_fallback_cannot_bypass_physical_attempt_cap(self):
        for status in (503, 400):
            with self.subTest(status=status):
                path = Path(self.folder.name) / f'ledger-{status}.json'
                ledger = SpendingLedger(path, self.rates, cap='.003')
                api = BoundedAPI(Settings(api_key='offline', llm_model=MODEL), ledger)
                dispatched = []

                def handler(request):
                    dispatched.append(request)
                    return httpx.Response(status, json={'error': {'message': 'mocked failure'}})

                transport = httpx.Client(transport=httpx.MockTransport(handler), event_hooks={
                    'request': [api._count_request], 'response': [api._response_headers],
                })
                api._client = OpenAI(api_key='offline', base_url=api.settings.base_url,
                                     max_retries=1, http_client=transport)
                try:
                    with self.assertRaises((ProviderError, BudgetExceeded)):
                        api.chat_completions([{'role': 'user', 'content': 'fixture'}],
                                             temperature=.2, top_p=1, max_tokens=1500)
                    self.assertEqual(len(dispatched), 1)
                    self.assertTrue(ledger.blocked)
                    self.assertLessEqual(ledger.accounted, ledger.cap)
                finally:
                    api.close()

    def test_snapshot_does_not_change_source_sqlite(self):
        import sqlite3
        source = Path(self.folder.name) / 'source'
        source.mkdir()
        with closing(sqlite3.connect(source / 'chroma.sqlite3')) as connection:
            connection.execute('create table evidence (id integer)')
            connection.execute('insert into evidence values (1)')
            connection.commit()
        before = (source / 'chroma.sqlite3').read_bytes()
        target = Path(self.folder.name) / 'copy'
        snapshot_store(source, target)
        self.assertEqual((source / 'chroma.sqlite3').read_bytes(), before)
        with closing(sqlite3.connect(target / 'chroma.sqlite3')) as connection:
            self.assertEqual(connection.execute('select id from evidence').fetchone(), (1,))
