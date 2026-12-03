from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.billing.models import DiscountCode
from apps.subscriptions.models import Plan


class Command(BaseCommand):
    help = 'Idempotently seed BaTax plans and explicitly enabled development/production coupons'

    def add_arguments(self, parser):
        coupon_group = parser.add_mutually_exclusive_group()
        coupon_group.add_argument('--development', action='store_true',
                                  help='Also seed the development-only coupon when enabled')
        coupon_group.add_argument('--production-coupon', action='store_true',
                                  help='Seed the explicitly enabled production BATAX100 promotion')

    @transaction.atomic
    def handle(self, *args, **options):
        free, _ = Plan.objects.update_or_create(
            code='free',
            defaults=dict(
                name_fa='پلن رایگان',
                description_fa='۴۰۰ تکس کوین هدیه برای شروع',
                coin_allocation=settings.FREE_PLAN_COINS,
                message_cost=settings.TAX_COIN_MESSAGE_COST,
                price_minor_units=0,
                currency=settings.PRO_PLAN_CURRENCY,
                is_active=True,
            ),
        )
        pro, _ = Plan.objects.update_or_create(
            code='pro',
            defaults=dict(
                name_fa='پلن حرفه‌ای',
                description_fa=f'{settings.PRO_PLAN_COINS} تکس کوین برای ظرفیت بیشتر',
                coin_allocation=settings.PRO_PLAN_COINS,
                message_cost=settings.TAX_COIN_MESSAGE_COST,
                price_minor_units=settings.PRO_PLAN_PRICE_MINOR_UNITS,
                currency=settings.PRO_PLAN_CURRENCY,
                is_active=True,
            ),
        )
        self.stdout.write(self.style.SUCCESS(f'Seeded plans: {free.code}, {pro.code}'))
        if options['development']:
            if not settings.ENABLE_DEVELOPMENT_COUPONS:
                self.stderr.write('ENABLE_DEVELOPMENT_COUPONS is false; skipping coupon seed')
                return
            code = settings.DEVELOPMENT_COUPON_CODE
            DiscountCode.objects.update_or_create(
                code=code,
                defaults=dict(
                    discount_percent=100,
                    applicable_plan=pro,
                    is_active=True,
                    max_redemptions_per_user=1,
                    development_only=True,
                ),
            )
            self.stdout.write(self.style.SUCCESS(f'Seeded development coupon {code}'))
        if options['production_coupon']:
            if settings.APP_ENV != 'production' or not settings.ENABLE_BATAX100_COUPON:
                self.stderr.write('Production BATAX100 coupon is not enabled; skipping coupon seed')
                return
            DiscountCode.objects.update_or_create(
                code='BATAX100',
                defaults=dict(
                    discount_percent=100,
                    applicable_plan=pro,
                    is_active=True,
                    starts_at=None,
                    expires_at=None,
                    max_redemptions=None,
                    max_redemptions_per_user=1,
                    development_only=False,
                ),
            )
            self.stdout.write(self.style.SUCCESS('Seeded production coupon BATAX100'))
