"""Coupon checkout regressions use only Django's isolated test database."""
import uuid
import os
import sys
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from unittest.mock import call, patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.db import close_old_connections, connection, connections
from django.utils import timezone
from rest_framework.test import APIClient

from apps.billing.models import CouponRedemption, DiscountCode, Order
from apps.billing.services import BillingError, create_order, preview_checkout
from apps.subscriptions.models import Plan, PlanActivation
from apps.wallet.models import Wallet


class ProductionCouponEntrypointTests(SimpleTestCase):
    def test_explicit_production_flag_runs_production_coupon_seed(self):
        from entrypoint import main

        with (
            patch.dict(os.environ, {
                'ENABLE_DEVELOPMENT_COUPONS': 'false',
                'ENABLE_BATAX100_COUPON': 'true',
            }),
            patch('entrypoint.subprocess.check_call') as check_call,
            patch('entrypoint.os.execvp') as execvp,
        ):
            main()

        self.assertIn(call([sys.executable, 'manage.py', 'seed_batax', '--production-coupon']),
                      check_call.call_args_list)
        execvp.assert_called_once()


@override_settings(ENABLE_DEVELOPMENT_COUPONS=True)
class CouponReliabilityTests(TestCase):
    def setUp(self):
        call_command('seed_batax', verbosity=0)
        self.user = get_user_model().objects.create_user('coupon@example.test', full_name='Test')
        self.wallet = Wallet.objects.create(user=self.user, available_balance=400)
        self.pro = Plan.objects.get(code='pro')
        self.coupon = DiscountCode.objects.create(
            code='BATAX100', discount_percent=100, applicable_plan=self.pro,
            development_only=True, max_redemptions_per_user=1,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def preview(self, **fields):
        return self.client.post('/api/v1/checkout/preview/', {
            'plan_code': 'pro', 'coupon_code': 'BATAX100', **fields,
        }, format='json')

    def order(self, **fields):
        return self.client.post('/api/v1/orders/', {
            'plan_code': 'pro', 'coupon_code': 'BATAX100',
            'idempotency_key': str(uuid.uuid4()), **fields,
        }, format='json')

    def test_valid_normalized_coupon_and_zero_cost_entitlement_are_idempotent(self):
        preview = self.preview(coupon_code=' batax100 ')
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data['discount_amount'], self.pro.price_minor_units)
        self.assertEqual(preview.data['final_amount'], 0)
        self.assertEqual(preview.data['coupon_code'], 'BATAX100')
        key = str(uuid.uuid4())
        first, replay = self.order(idempotency_key=key), self.order(idempotency_key=key)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.data['id'], replay.data['id'])
        self.assertEqual(first.data['status'], 'COMPLETED')
        self.assertEqual(first.data['final_amount'], 0)
        self.assertEqual(CouponRedemption.objects.count(), 1)
        self.assertEqual(PlanActivation.objects.filter(status='ACTIVE').count(), 1)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.available_balance, self.pro.coin_allocation)
        again = self.order()
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.data['code'], 'COUPON_ALREADY_USED')

    def test_invalid_inactive_expired_future_and_plan_restrictions(self):
        self.assertEqual(self.preview(coupon_code='unknown').data['code'], 'INVALID_COUPON')
        for field, value, code in [
            ('is_active', False, 'INVALID_COUPON'),
            ('expires_at', timezone.now() - timedelta(days=1), 'COUPON_EXPIRED'),
            ('starts_at', timezone.now() + timedelta(days=1), 'COUPON_NOT_STARTED'),
            ('applicable_plan', Plan.objects.get(code='free'), 'COUPON_PLAN_MISMATCH'),
        ]:
            original = getattr(self.coupon, field)
            setattr(self.coupon, field, value)
            self.coupon.save()
            self.assertEqual(self.preview().data['code'], code)
            setattr(self.coupon, field, original)
            self.coupon.save()
        self.assertEqual(CouponRedemption.objects.count(), 0)

    @override_settings(ENABLE_DEVELOPMENT_COUPONS=False)
    def test_development_gate_is_preserved(self):
        self.assertEqual(self.preview().data['code'], 'COUPON_DISABLED')
        self.assertEqual(self.order().status_code, 400)
        self.assertFalse(Order.objects.exists())

    def test_exhausted_coupon_and_zero_per_user_allowance(self):
        self.coupon.max_redemptions = 0
        self.coupon.save()
        self.assertEqual(self.preview().data['code'], 'COUPON_LIMIT')
        self.coupon.max_redemptions = None
        self.coupon.max_redemptions_per_user = 0
        self.coupon.save()
        self.assertEqual(self.preview().status_code, 400)

    def test_nonzero_discount_and_client_amounts_cannot_grant_free_plan(self):
        self.coupon.discount_percent = 25
        self.coupon.save()
        preview = self.preview(discount_amount=self.pro.price_minor_units, final_amount=0, discount_type='fixed')
        self.assertEqual(preview.data['discount_amount'], round(self.pro.price_minor_units * .25))
        self.assertGreater(preview.data['final_amount'], 0)
        self.assertEqual(self.order(final_amount=0, discount_percent=100).data['code'], 'PAYMENT_UNAVAILABLE')
        self.assertFalse(CouponRedemption.objects.exists())
        self.assertFalse(PlanActivation.objects.exists())

    def test_invalid_input_and_percent_configuration_are_rejected(self):
        for value in (17, ['BATAX100'], {'code': 'BATAX100'}):
            self.assertEqual(self.preview(coupon_code=value).status_code, 400)
        self.coupon.discount_percent = 101
        self.coupon.save()
        self.assertEqual(self.preview().status_code, 400)

    def test_authentication_required(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.preview().status_code, 401)
        self.assertEqual(self.order().status_code, 401)

    def test_global_limit_is_enforced_after_another_user_redeems(self):
        self.coupon.max_redemptions = 1
        self.coupon.save()
        other = get_user_model().objects.create_user('other@example.test', full_name='Other')
        Wallet.objects.create(user=other, available_balance=400)
        self.client.force_authenticate(other)
        self.assertEqual(self.order().status_code, 201)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.order().data['code'], 'COUPON_LIMIT')
        self.assertEqual(CouponRedemption.objects.count(), 1)

    def test_wallet_failure_rolls_back_order_redemption_and_entitlements(self):
        self.wallet.reserved_balance = 100
        self.wallet.save()
        self.assertEqual(self.order().data['code'], 'PENDING_RESERVATIONS')
        self.assertFalse(CouponRedemption.objects.exists())
        self.assertFalse(PlanActivation.objects.exists())
        self.assertFalse(Order.objects.exists())

    def test_coupon_revoked_after_preview_cannot_complete_order(self):
        self.assertEqual(self.preview().status_code, 200)
        self.coupon.is_active = False
        self.coupon.save()
        self.assertEqual(self.order().data['code'], 'INVALID_COUPON')
        self.assertFalse(CouponRedemption.objects.exists())


@override_settings(APP_ENV='production', ENABLE_DEVELOPMENT_COUPONS=False, ENABLE_BATAX100_COUPON=True)
class ProductionCouponFlowTests(TestCase):
    def setUp(self):
        call_command('seed_batax', verbosity=0)
        pro = Plan.objects.get(code='pro')
        DiscountCode.objects.create(
            code='BATAX100', discount_percent=25, applicable_plan=pro,
            is_active=False, starts_at=timezone.now() + timedelta(days=1),
            expires_at=timezone.now() - timedelta(days=1), max_redemptions=0,
            max_redemptions_per_user=0, development_only=True,
        )
        call_command('seed_batax', '--production-coupon', verbosity=0)
        self.user = get_user_model().objects.create_user('production-coupon@example.test', full_name='Test')
        self.wallet = Wallet.objects.create(user=self.user, available_balance=400)
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_production_seed_and_checkout_grant_one_pro_allocation(self):
        coupon = DiscountCode.objects.get(code='BATAX100')
        self.assertTrue(coupon.is_active)
        self.assertFalse(coupon.development_only)
        self.assertEqual(coupon.discount_percent, 100)
        self.assertEqual(coupon.applicable_plan.code, 'pro')
        self.assertIsNone(coupon.starts_at)
        self.assertIsNone(coupon.expires_at)
        self.assertIsNone(coupon.max_redemptions)
        self.assertEqual(coupon.max_redemptions_per_user, 1)

        preview = self.client.post('/api/v1/checkout/preview/', {
            'plan_code': 'pro', 'coupon_code': ' batax100 ',
        }, format='json')
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertEqual(preview.data['original_amount'], 990000)
        self.assertEqual(preview.data['discount_amount'], 990000)
        self.assertEqual(preview.data['final_amount'], 0)
        self.assertEqual(preview.data['coupon_code'], 'BATAX100')
        wrong_plan = self.client.post('/api/v1/checkout/preview/', {
            'plan_code': 'free', 'coupon_code': 'BATAX100',
        }, format='json')
        self.assertEqual(wrong_plan.status_code, 400)
        self.assertEqual(wrong_plan.data['code'], 'COUPON_PLAN_MISMATCH')

        key = str(uuid.uuid4())
        payload = {'plan_code': 'pro', 'coupon_code': 'BATAX100', 'idempotency_key': key}
        first = self.client.post('/api/v1/orders/', payload, format='json')
        replay = self.client.post('/api/v1/orders/', {
            **payload, 'coupon_code': ' batax100 ',
        }, format='json')
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(replay.status_code, 201, replay.content)
        self.assertEqual(first.data['id'], replay.data['id'])
        self.assertEqual(Order.objects.filter(user=self.user).count(), 1)
        self.assertEqual(CouponRedemption.objects.filter(user=self.user).count(), 1)
        self.assertEqual(PlanActivation.objects.filter(user=self.user, status='ACTIVE').count(), 1)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.available_balance, 4000)
        self.assertEqual(self.wallet.reserved_balance, 0)
        self.assertEqual(self.wallet.transactions.count(), 2)
        self.assertEqual(self.wallet.transactions.filter(
            idempotency_key=f'pro-upgrade:{first.data["id"]}:grant',
        ).count(), 1)

        conflict = self.client.post('/api/v1/orders/', {
            'plan_code': 'pro', 'idempotency_key': key,
        }, format='json')
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.data['code'], 'IDEMPOTENCY_CONFLICT')
        changed_plan = self.client.post('/api/v1/orders/', {
            **payload, 'plan_code': 'free',
        }, format='json')
        self.assertEqual(changed_plan.status_code, 409)
        self.assertEqual(changed_plan.data['code'], 'IDEMPOTENCY_CONFLICT')
        used = self.client.post('/api/v1/checkout/preview/', {
            'plan_code': 'pro', 'coupon_code': 'BATAX100',
        }, format='json')
        self.assertEqual(used.status_code, 400)
        self.assertEqual(used.data['code'], 'COUPON_ALREADY_USED')
        another_user = get_user_model().objects.create_user(
            'another-eligible-user@example.test', full_name='Test',
        )
        Wallet.objects.create(user=another_user, available_balance=400)
        self.client.force_authenticate(another_user)
        other_preview = self.client.post('/api/v1/checkout/preview/', {
            'plan_code': 'pro', 'coupon_code': 'BATAX100',
        }, format='json')
        self.assertEqual(other_preview.status_code, 200, other_preview.content)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.available_balance, 4000)


@override_settings(APP_ENV='production', ENABLE_DEVELOPMENT_COUPONS=False, ENABLE_BATAX100_COUPON=False)
class DisabledProductionCouponSeedTests(TestCase):
    def test_coupon_is_not_seeded_without_explicit_production_enable(self):
        call_command('seed_batax', verbosity=0)
        call_command('seed_batax', '--production-coupon', verbosity=0)
        pro = Plan.objects.get(code='pro')
        coupon = DiscountCode.objects.create(
            code='BATAX100', discount_percent=100, applicable_plan=pro,
            is_active=True, development_only=False,
        )
        self.assertEqual(DiscountCode.objects.get(code='BATAX100'), coupon)
        user = get_user_model().objects.create_user('disabled-coupon@example.test', full_name='Test')
        with self.assertRaisesRegex(BillingError, 'کد تخفیف در محیط فعلی فعال نیست'):
            preview_checkout(user, plan_code='pro', coupon_code='BATAX100')


@skipUnless(connection.vendor == 'postgresql', 'Requires PostgreSQL row locks')
@override_settings(APP_ENV='production', ENABLE_DEVELOPMENT_COUPONS=False, ENABLE_BATAX100_COUPON=True)
class ConcurrentCouponTests(TransactionTestCase):
    def setUp(self):
        call_command('seed_batax', verbosity=0)
        self.users = [get_user_model().objects.create_user(f'parallel{i}@example.test', full_name='Test')
                      for i in range(2)]
        for user in self.users:
            Wallet.objects.create(user=user, available_balance=400)
        call_command('seed_batax', '--production-coupon', verbosity=0)
        self.coupon = DiscountCode.objects.get(code='BATAX100')

    def run_parallel(self, users):
        barrier = Barrier(2)

        def purchase(user_id):
            close_old_connections()
            try:
                user = get_user_model().objects.get(pk=user_id)
                barrier.wait(timeout=10)
                return create_order(user, plan_code='pro', coupon_code='BATAX100',
                                    idempotency_key=str(uuid.uuid4())).status
            except BillingError as error:
                return error.code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(purchase, [u.pk for u in users]))

    def test_global_last_redemption_cannot_be_granted_twice(self):
        self.coupon.max_redemptions = 1
        self.coupon.save()
        outcomes = self.run_parallel(self.users)
        self.assertCountEqual(outcomes, ['COMPLETED', 'COUPON_LIMIT'])
        self.assertEqual(CouponRedemption.objects.count(), 1)
        self.assertEqual(Order.objects.filter(status='COMPLETED').count(), 1)

    def test_same_user_cannot_redeem_twice_concurrently(self):
        self.coupon.max_redemptions = None
        self.coupon.save()
        outcomes = self.run_parallel([self.users[0], self.users[0]])
        self.assertCountEqual(outcomes, ['COMPLETED', 'COUPON_ALREADY_USED'])
        self.assertEqual(CouponRedemption.objects.count(), 1)
        self.assertEqual(PlanActivation.objects.filter(status='ACTIVE').count(), 1)

    def test_same_idempotency_key_concurrently_returns_one_order_and_one_credit(self):
        user = self.users[0]
        key = str(uuid.uuid4())
        barrier = Barrier(2)

        def purchase():
            close_old_connections()
            try:
                concurrent_user = get_user_model().objects.get(pk=user.pk)
                barrier.wait(timeout=10)
                return create_order(
                    concurrent_user, plan_code='pro', coupon_code='BATAX100', idempotency_key=key,
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            orders = list(pool.map(lambda _index: purchase(), range(2)))
        self.assertEqual(orders[0].pk, orders[1].pk)
        self.assertEqual(Order.objects.filter(user=user).count(), 1)
        self.assertEqual(CouponRedemption.objects.filter(user=user).count(), 1)
        wallet = Wallet.objects.get(user=user)
        self.assertEqual(wallet.available_balance, 4000)
        self.assertEqual(wallet.transactions.filter(transaction_type='PRO_PLAN_GRANT').count(), 1)
