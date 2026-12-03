"""Orders, coupons, and development checkout."""
from __future__ import annotations

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.billing.models import CouponRedemption, DiscountCode, Order
from apps.subscriptions.models import Plan, PlanActivation
from apps.wallet.services import WalletError, apply_pro_balance


class BillingError(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None):
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def preview_checkout(user, *, plan_code: str, coupon_code: str | None = None) -> dict:
    if not isinstance(plan_code, str):
        raise BillingError('PLAN_NOT_FOUND', 'پلن انتخاب‌شده یافت نشد.')
    if coupon_code is not None and not isinstance(coupon_code, str):
        raise BillingError('INVALID_COUPON', 'کد تخفیف باید به‌صورت متن ارسال شود.')
    plan = Plan.objects.filter(code=plan_code, is_active=True).first()
    if plan is None:
        raise BillingError('PLAN_NOT_FOUND', 'پلن انتخاب‌شده یافت نشد.')
    original = plan.price_minor_units
    discount = 0
    coupon = None
    if coupon_code:
        coupon = _validate_coupon(user, coupon_code=coupon_code, plan=plan, for_update=False)
        discount = int(round(original * (coupon.discount_percent / 100.0)))
        discount = min(discount, original)
    final = original - discount
    return {
        'plan': {'code': plan.code, 'name_fa': plan.name_fa, 'coin_allocation': plan.coin_allocation},
        'original_amount': original,
        'discount_amount': discount,
        'final_amount': final,
        'currency': plan.currency,
        'coupon_code': coupon.code if coupon else None,
        'upgrade_policy_fa': (
            f'در نسخه توسعه، با اولین ارتقا از پلن رایگان به حرفه‌ای، موجودی کیف پول روی '
            f'{plan.coin_allocation} تکس کوین تنظیم می‌شود (نه جمع با باقیمانده رایگان). '
            f'تمدید خودکار وجود ندارد.'
        ),
        'payment_note_fa': (
            None if final == 0 else 'درگاه پرداخت آنلاین در نسخه توسعه فعال نیست.'
        ),
    }


def _validate_coupon(user, *, coupon_code: str, plan: Plan, for_update: bool = False) -> DiscountCode:
    code = (coupon_code or '').strip().upper()
    qs = DiscountCode.objects.all()
    if for_update:
        qs = qs.select_for_update()
    coupon = qs.filter(code=code).first()
    if coupon is None or not coupon.is_active:
        raise BillingError('INVALID_COUPON', 'کد تخفیف معتبر نیست.')
    if not 0 <= coupon.discount_percent <= 100:
        raise BillingError('INVALID_COUPON', 'تنظیمات این کد تخفیف معتبر نیست.')
    if coupon.development_only and not settings.ENABLE_DEVELOPMENT_COUPONS:
        raise BillingError('COUPON_DISABLED', 'این کد تخفیف در محیط فعلی فعال نیست.')
    if coupon.code == 'BATAX100' and not coupon.development_only and not settings.ENABLE_BATAX100_COUPON:
        raise BillingError('COUPON_DISABLED', 'این کد تخفیف در محیط فعلی فعال نیست.')
    if coupon.applicable_plan_id != plan.id:
        raise BillingError('COUPON_PLAN_MISMATCH', 'این کد تخفیف برای پلن انتخاب‌شده قابل استفاده نیست.')
    now = timezone.now()
    if coupon.starts_at and now < coupon.starts_at:
        raise BillingError('COUPON_NOT_STARTED', 'زمان استفاده از این کد هنوز فرا نرسیده است.')
    if coupon.expires_at and now > coupon.expires_at:
        raise BillingError('COUPON_EXPIRED', 'اعتبار این کد تخفیف به پایان رسیده است.')
    if CouponRedemption.objects.filter(user=user, discount_code=coupon).exists():
        raise BillingError('COUPON_ALREADY_USED', 'شما قبلاً از این کد تخفیف استفاده کرده‌اید.')
    if coupon.max_redemptions_per_user < 1:
        raise BillingError('COUPON_LIMIT_PER_USER', 'سقف استفاده شما از این کد تکمیل شده است.')
    if coupon.max_redemptions is not None and coupon.redemptions.count() >= coupon.max_redemptions:
        raise BillingError('COUPON_LIMIT', 'سقف استفاده از این کد تکمیل شده است.')
    return coupon


@transaction.atomic
def create_order(user, *, plan_code: str, coupon_code: str | None, idempotency_key: str) -> Order:
    if not isinstance(idempotency_key, str) or not idempotency_key.strip() or len(idempotency_key) > 128:
        raise BillingError('INVALID_REQUEST', 'کلید یکتای سفارش معتبر نیست.')
    if not isinstance(plan_code, str):
        raise BillingError('PLAN_NOT_FOUND', 'پلن انتخاب‌شده یافت نشد.')
    if coupon_code is not None and not isinstance(coupon_code, str):
        raise BillingError('INVALID_COUPON', 'کد تخفیف باید به‌صورت متن ارسال شود.')
    requested_coupon = coupon_code.strip().upper() if coupon_code else None

    # Serialize order creation/replay per user so a concurrent duplicate cannot
    # create a second order before the idempotency constraint is reached.
    user.__class__.objects.select_for_update().get(pk=user.pk)
    existing = Order.objects.filter(user=user, idempotency_key=idempotency_key).first()
    if existing:
        existing_coupon = existing.discount_code.code if existing.discount_code_id else None
        if (existing.plan.code != plan_code or existing_coupon != requested_coupon):
            raise BillingError(
                'IDEMPOTENCY_CONFLICT',
                'این کلید درخواست قبلاً برای پلن یا کد تخفیف دیگری استفاده شده است.',
            )
        return existing
    preview = preview_checkout(user, plan_code=plan_code, coupon_code=coupon_code)
    plan = Plan.objects.get(code=plan_code)
    coupon = None
    if preview['coupon_code']:
        coupon = _validate_coupon(user, coupon_code=preview['coupon_code'], plan=plan, for_update=True)
    order = Order.objects.create(
        user=user,
        plan=plan,
        original_amount=preview['original_amount'],
        discount_amount=preview['discount_amount'],
        final_amount=preview['final_amount'],
        currency=preview['currency'],
        status=Order.Status.PENDING,
        discount_code=coupon,
        idempotency_key=idempotency_key,
        metadata={'upgrade_policy': 'set_balance_to_pro_allocation'},
    )
    if order.final_amount > 0:
        order.status = Order.Status.FAILED
        order.metadata['failure'] = 'online_payment_unavailable'
        order.save(update_fields=['status', 'metadata'])
        raise BillingError(
            'PAYMENT_UNAVAILABLE',
            'درگاه پرداخت آنلاین در نسخه توسعه فعال نیست.',
            {'order_id': str(order.id), 'final_amount': order.final_amount},
        )
    return _complete_zero_cost_order(order)


def _complete_zero_cost_order(order: Order) -> Order:
    if order.status == Order.Status.COMPLETED:
        return order
    user = order.user
    PlanActivation.objects.filter(user=user, status=PlanActivation.Status.ACTIVE).update(
        status=PlanActivation.Status.SUPERSEDED,
    )
    PlanActivation.objects.create(
        user=user,
        plan=order.plan,
        status=PlanActivation.Status.ACTIVE,
        source_order_id=order.id,
    )
    if order.discount_code_id:
        CouponRedemption.objects.create(user=user, discount_code=order.discount_code, order=order)
    try:
        apply_pro_balance(
            user,
            coins=order.plan.coin_allocation,
            reference_id=str(order.id),
            idempotency_key=f'pro-upgrade:{order.id}',
        )
    except WalletError as error:
        raise BillingError(error.code, error.message, error.details) from error
    order.status = Order.Status.COMPLETED
    order.completed_at = timezone.now()
    order.save(update_fields=['status', 'completed_at'])
    return order
