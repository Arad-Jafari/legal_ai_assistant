"""BaTax backend API tests with mocked RAG."""
from __future__ import annotations

import json
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock

from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from apps.assistant.rag_service import configure_assistant_factory
from apps.billing.models import CouponRedemption, Order
from apps.chats.models import Conversation, Message
from apps.subscriptions.models import Plan, PlanActivation
from apps.wallet.models import CoinTransaction, Wallet


def _answered(question='q'):
    from ai.pipeline_types import (
        AssistantResponse, CitedSourceView, PipelineTimings, PipelineUsage, StageUsage,
    )
    return AssistantResponse(
        request_id=str(uuid.uuid4()),
        status='ANSWERED',
        question=question,
        answer='پاسخ آزمایشی با ارجاع [S1]',
        sources=[CitedSourceView(
            source_id='S1', record_id='civil-00011', law_name='قانون مدنی',
            article_label='ماده ۱۰', legal_status='unverified', requires_review=True,
        )],
        cited_source_ids=['S1'],
        available_source_ids=['S1'],
        warnings=['هشدار: اعتبار، کامل بودن و آخرین اصلاحات منابع حقوقی باید با مراجع رسمی بررسی شود.'],
        usage=PipelineUsage(
            embedding=StageUsage(logical_api_requests=1, usage_complete=True),
            generation=StageUsage(logical_api_requests=1, usage_complete=True),
            total_logical_api_requests=2,
            usage_complete=True,
        ),
        timings=PipelineTimings(total_pipeline_seconds=0.01),
    )


class BaTaxAPITests(TestCase):
    def setUp(self):
        from django.core.management import call_command
        call_command('seed_batax', verbosity=0)
        with override_settings(ENABLE_DEVELOPMENT_COUPONS=True):
            call_command('seed_batax', '--development', verbosity=0)
        self.client = APIClient()
        configure_assistant_factory(lambda: MagicMock(ask=lambda req: _answered(req.question), close=lambda: None))

    def tearDown(self):
        configure_assistant_factory(None)

    def _register(self, email='user@example.com'):
        response = self.client.post('/api/v1/auth/register/', {
            'full_name': 'کاربر تست',
            'email': email,
            'password': 'StrongPass123!',
            'password_confirm': 'StrongPass123!',
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return response.data

    def test_registration_grants_400_coins_once(self):
        data = self._register()
        self.assertEqual(data['user']['wallet']['available_balance'], 400)
        self.assertEqual(data['user']['plan']['code'], 'free')
        wallet = Wallet.objects.get()
        self.assertEqual(CoinTransaction.objects.filter(
            wallet=wallet, transaction_type='INITIAL_FREE_GRANT',
        ).count(), 1)

    def test_duplicate_email_rejected(self):
        self._register()
        self.client.credentials()
        response = self.client.post('/api/v1/auth/register/', {
            'full_name': 'دیگر',
            'email': 'user@example.com',
            'password': 'StrongPass123!',
            'password_confirm': 'StrongPass123!',
        }, format='json')
        self.assertEqual(response.status_code, 400)

    def test_login_and_me(self):
        self._register()
        self.client.credentials()
        login = self.client.post('/api/v1/auth/login/', {
            'email': 'user@example.com', 'password': 'StrongPass123!',
        }, format='json')
        self.assertEqual(login.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        me = self.client.get('/api/v1/auth/me/')
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data['email'], 'user@example.com')

    def test_billable_message_charges_100(self):
        self._register()
        conv = self.client.post('/api/v1/conversations/', {}, format='json')
        cid = conv.data['id']
        msg = self.client.post(f'/api/v1/conversations/{cid}/messages/', {
            'content': 'شرایط اعتبار قرارداد خصوصی چیست؟',
            'idempotency_key': str(uuid.uuid4()),
        }, format='json')
        self.assertEqual(msg.status_code, 201, msg.content)
        self.assertEqual(msg.data['charged_coins'], 100)
        self.assertEqual(msg.data['wallet']['available_balance'], 300)
        self.assertEqual(Message.objects.filter(role='assistant').count(), 1)
        self.assertTrue(Message.objects.filter(role='assistant').first().citations.exists())

    def test_idempotent_message_no_double_charge(self):
        self._register()
        conv = self.client.post('/api/v1/conversations/', {}, format='json')
        cid = conv.data['id']
        key = str(uuid.uuid4())
        payload = {'content': 'پرسش یک', 'idempotency_key': key}
        first = self.client.post(f'/api/v1/conversations/{cid}/messages/', payload, format='json')
        second = self.client.post(f'/api/v1/conversations/{cid}/messages/', payload, format='json')
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(first.data['request_id'], second.data['request_id'])
        self.assertEqual(Wallet.objects.get().available_balance, 300)

    def test_insufficient_coins(self):
        self._register()
        Wallet.objects.update(available_balance=50)
        conv = self.client.post('/api/v1/conversations/', {}, format='json')
        cid = conv.data['id']
        msg = self.client.post(f'/api/v1/conversations/{cid}/messages/', {
            'content': 'پرسش', 'idempotency_key': str(uuid.uuid4()),
        }, format='json')
        self.assertEqual(msg.status_code, 402)
        self.assertEqual(msg.data['code'], 'INSUFFICIENT_COINS')

    def test_provider_failure_releases_reservation(self):
        from ai.pipeline_types import AssistantResponse, PipelineUsage, PipelineTimings
        configure_assistant_factory(lambda: MagicMock(ask=lambda req: AssistantResponse(
            request_id='x', status='PROVIDER_ERROR', question=req.question,
            usage=PipelineUsage(), timings=PipelineTimings(),
        ), close=lambda: None))
        self._register('fail@example.com')
        conv = self.client.post('/api/v1/conversations/', {}, format='json')
        cid = conv.data['id']
        msg = self.client.post(f'/api/v1/conversations/{cid}/messages/', {
            'content': 'پرسش', 'idempotency_key': str(uuid.uuid4()),
        }, format='json')
        self.assertEqual(msg.status_code, 201)
        self.assertEqual(msg.data['charged_coins'], 0)
        self.assertEqual(Wallet.objects.get().available_balance, 400)
        self.assertEqual(Wallet.objects.get().reserved_balance, 0)

    @override_settings(ENABLE_DEVELOPMENT_COUPONS=True)
    def test_batax100_pro_upgrade(self):
        from django.core.management import call_command
        call_command('seed_batax', '--development', verbosity=0)
        self._register('pro@example.com')
        preview = self.client.post('/api/v1/checkout/preview/', {
            'plan_code': 'pro', 'coupon_code': 'BATAX100',
        }, format='json')
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data['final_amount'], 0)
        order = self.client.post('/api/v1/orders/', {
            'plan_code': 'pro', 'coupon_code': 'BATAX100', 'idempotency_key': str(uuid.uuid4()),
        }, format='json')
        self.assertEqual(order.status_code, 201, order.content)
        self.assertEqual(
            Wallet.objects.get(user__email='pro@example.com').available_balance,
            4000,
        )
        self.assertEqual(
            Plan.objects.get(code='pro').coin_allocation, 4000,
        )
        self.assertEqual(PlanActivation.objects.get(status='ACTIVE').plan.code, 'pro')
        self.assertEqual(CouponRedemption.objects.count(), 1)

    def test_nonzero_order_without_coupon_fails(self):
        self._register('pay@example.com')
        order = self.client.post('/api/v1/orders/', {
            'plan_code': 'pro', 'idempotency_key': str(uuid.uuid4()),
        }, format='json')
        self.assertEqual(order.status_code, 400)
        self.assertEqual(order.data['code'], 'PAYMENT_UNAVAILABLE')
        self.assertFalse(Order.objects.filter(status='COMPLETED').exists())

    def test_idor_conversation(self):
        self._register('a@example.com')
        conv = self.client.post('/api/v1/conversations/', {'title': 'مال من'}, format='json')
        cid = conv.data['id']
        self.client.credentials()
        self._register('b@example.com')
        stolen = self.client.get(f'/api/v1/conversations/{cid}/')
        self.assertEqual(stolen.status_code, 404)

    def test_user_isolation_wallet_and_messages(self):
        self._register('owner@example.com')
        conv = self.client.post('/api/v1/conversations/', {}, format='json')
        cid = conv.data['id']
        msg = self.client.post(f'/api/v1/conversations/{cid}/messages/', {
            'content': 'پرسش مالک', 'idempotency_key': str(uuid.uuid4()),
        }, format='json')
        self.assertEqual(msg.status_code, 201)
        request_id = msg.data['request_id']
        owner_wallet = self.client.get('/api/v1/wallet/')
        self.assertEqual(owner_wallet.status_code, 200)
        self.assertEqual(owner_wallet.data['available_balance'], 300)
        self.client.credentials()
        self._register('intruder@example.com')
        self.assertEqual(self.client.get(f'/api/v1/conversations/{cid}/').status_code, 404)
        self.assertEqual(
            self.client.get(f'/api/v1/conversations/{cid}/messages/').status_code, 404,
        )
        stolen_status = self.client.get(f'/api/v1/assistant/requests/{request_id}/')
        self.assertIn(stolen_status.status_code, {403, 404})
        wallet = self.client.get('/api/v1/wallet/')
        self.assertEqual(wallet.status_code, 200)
        self.assertEqual(wallet.data['available_balance'], 400)

    def test_idempotency_key_payload_conflict(self):
        self._register('idem@example.com')
        conv = self.client.post('/api/v1/conversations/', {}, format='json')
        cid = conv.data['id']
        key = str(uuid.uuid4())
        first = self.client.post(f'/api/v1/conversations/{cid}/messages/', {
            'content': 'پرسش الف', 'idempotency_key': key,
        }, format='json')
        second = self.client.post(f'/api/v1/conversations/{cid}/messages/', {
            'content': 'پرسش ب', 'idempotency_key': key,
        }, format='json')
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.data['code'], 'IDEMPOTENCY_CONFLICT')
        self.assertEqual(Wallet.objects.get().available_balance, 300)

    def test_invalid_citations_release_reservation(self):
        from ai.pipeline_types import AssistantResponse, PipelineUsage, PipelineTimings
        configure_assistant_factory(lambda: MagicMock(ask=lambda req: AssistantResponse(
            request_id='x', status='INVALID_CITATIONS', question=req.question,
            usage=PipelineUsage(), timings=PipelineTimings(),
            limitations=['Unknown source identifier: S99'],
        ), close=lambda: None))
        self._register('invalidcite@example.com')
        conv = self.client.post('/api/v1/conversations/', {}, format='json')
        cid = conv.data['id']
        msg = self.client.post(f'/api/v1/conversations/{cid}/messages/', {
            'content': 'پرسش', 'idempotency_key': str(uuid.uuid4()),
        }, format='json')
        self.assertEqual(msg.status_code, 201)
        self.assertEqual(msg.data['charged_coins'], 0)
        wallet = Wallet.objects.get(user__email='invalidcite@example.com')
        self.assertEqual(wallet.available_balance, 400)
        self.assertEqual(wallet.reserved_balance, 0)

    def test_four_successful_messages_then_insufficient(self):
        self._register('spend@example.com')
        conv = self.client.post('/api/v1/conversations/', {}, format='json')
        cid = conv.data['id']
        for index in range(4):
            msg = self.client.post(f'/api/v1/conversations/{cid}/messages/', {
                'content': f'پرسش {index}', 'idempotency_key': str(uuid.uuid4()),
            }, format='json')
            self.assertEqual(msg.status_code, 201, msg.content)
        self.assertEqual(Wallet.objects.get().available_balance, 0)
        blocked = self.client.post(f'/api/v1/conversations/{cid}/messages/', {
            'content': 'پرسش پنجم', 'idempotency_key': str(uuid.uuid4()),
        }, format='json')
        self.assertEqual(blocked.status_code, 402)
        self.assertEqual(blocked.data['code'], 'INSUFFICIENT_COINS')
        self.assertEqual(Wallet.objects.get().available_balance, 0)

    def test_plans_public(self):
        self.client.credentials()
        plans = self.client.get('/api/v1/plans/')
        self.assertEqual(plans.status_code, 200)
        codes = {p['code'] for p in plans.data}
        self.assertEqual(codes, {'free', 'pro'})

    def test_health(self):
        live = self.client.get('/api/health/live/')
        self.assertEqual(live.status_code, 200)
        with unittest.mock.patch(
            'rag.knowledge_base.lightweight_readiness',
            return_value={
                'ready': True,
                'dataset': True,
                'collection': 'iranian_legal_qwen3_embedding_8b_v2',
                'records': 3856,
                'embedding_model': 'qwen/qwen3-embedding-8b',
                'dimensions': 4096,
            },
        ):
            ready = self.client.get('/api/health/ready/')
        self.assertEqual(ready.status_code, 200)
        self.assertTrue(ready.data['checks']['knowledge_base'])
        with unittest.mock.patch(
            'rag.knowledge_base.lightweight_readiness',
            return_value={
                'ready': False,
                'dataset': False,
                'collection': None,
                'records': None,
                'embedding_model': None,
                'dimensions': None,
            },
        ):
            not_ready = self.client.get('/api/health/ready/')
        self.assertEqual(not_ready.status_code, 503)
        self.assertFalse(not_ready.data['ready'])

    def test_infrastructure_failure_keeps_coins_and_answers(self):
        from apps.assistant.status_map import KNOWLEDGE_BASE_UNAVAILABLE_FA
        configure_assistant_factory(lambda: MagicMock(ask=MagicMock(side_effect=RuntimeError('hidden traceback')), close=lambda: None))
        self._register('infra@example.com')
        conv = self.client.post('/api/v1/conversations/', {}, format='json')
        response = self.client.post(f"/api/v1/conversations/{conv.data['id']}/messages/", {
            'content': 'ماده ۱۰۵ قانون مالیات‌های مستقیم درباره چیست؟',
            'idempotency_key': str(uuid.uuid4()),
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.data['charged_coins'], 0)
        self.assertEqual(response.data['wallet']['available_balance'], 400)
        self.assertEqual(response.data['message']['content'], KNOWLEDGE_BASE_UNAVAILABLE_FA)
        self.assertNotIn('traceback', response.data['message']['content'].lower())
        self.assertNotIn('RuntimeError', json.dumps(response.data))
        self.assertEqual(Message.objects.filter(role='assistant').count(), 1)


@override_settings(ENABLE_DEVELOPMENT_COUPONS=False)
class ProductionCouponTests(TestCase):
    def setUp(self):
        from django.core.management import call_command
        call_command('seed_batax', verbosity=0)
        Plan.objects.get(code='pro')
        from apps.billing.models import DiscountCode
        DiscountCode.objects.create(
            code='BATAX100', discount_percent=100, applicable_plan=Plan.objects.get(code='pro'),
            development_only=True, is_active=True,
        )
        self.client = APIClient()

    def test_dev_coupon_blocked(self):
        reg = self.client.post('/api/v1/auth/register/', {
            'full_name': 'ع', 'email': 'c@example.com',
            'password': 'StrongPass123!', 'password_confirm': 'StrongPass123!',
        }, format='json')
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {reg.data['access']}")
        preview = self.client.post('/api/v1/checkout/preview/', {
            'plan_code': 'pro', 'coupon_code': 'BATAX100',
        }, format='json')
        self.assertEqual(preview.status_code, 400)
        self.assertEqual(preview.data['code'], 'COUPON_DISABLED')


class ConcurrentReservationTests(TransactionTestCase):
    def setUp(self):
        from django.core.management import call_command
        call_command('seed_batax', verbosity=0)
        configure_assistant_factory(lambda: MagicMock(
            ask=lambda req: _answered(req.question), close=lambda: None,
        ))
        self.client_factory = APIClient

    def tearDown(self):
        configure_assistant_factory(None)

    def test_concurrent_spend_with_100_coins(self):
        if connection.vendor == 'sqlite':
            self.skipTest('SQLite locking is not a substitute for PostgreSQL concurrency verification')
        client = APIClient()
        reg = client.post('/api/v1/auth/register/', {
            'full_name': 'همزمان', 'email': 'conc@example.com',
            'password': 'StrongPass123!', 'password_confirm': 'StrongPass123!',
        }, format='json')
        token = reg.data['access']
        Wallet.objects.filter(user__email='conc@example.com').update(available_balance=100)
        conv = client.post(
            '/api/v1/conversations/', {}, format='json',
            HTTP_AUTHORIZATION=f'Bearer {token}',
        )
        cid = conv.data['id']

        def send(key, text):
            c = APIClient()
            return c.post(
                f'/api/v1/conversations/{cid}/messages/',
                {'content': text, 'idempotency_key': key},
                format='json',
                HTTP_AUTHORIZATION=f'Bearer {token}',
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(send, str(uuid.uuid4()), 'پرسش اول'),
                pool.submit(send, str(uuid.uuid4()), 'پرسش دوم'),
            ]
            results = [f.result() for f in futures]
        statuses = sorted(r.status_code for r in results)
        self.assertEqual(statuses, [201, 402])
        wallet = Wallet.objects.get(user__email='conc@example.com')
        self.assertGreaterEqual(wallet.available_balance, 0)
        self.assertEqual(wallet.reserved_balance, 0)
        self.assertEqual(wallet.available_balance, 0)
