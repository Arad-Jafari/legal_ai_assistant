from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class DiscountCode(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=64, unique=True)
    discount_percent = models.PositiveSmallIntegerField()
    applicable_plan = models.ForeignKey('subscriptions.Plan', on_delete=models.CASCADE, related_name='discount_codes')
    is_active = models.BooleanField(default=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    max_redemptions = models.PositiveIntegerField(null=True, blank=True)
    max_redemptions_per_user = models.PositiveIntegerField(default=1)
    development_only = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'کد تخفیف'
        verbose_name_plural = 'کدهای تخفیف'

    def save(self, *args, **kwargs):
        self.code = (self.code or '').strip().upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.code


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'در انتظار'
        COMPLETED = 'COMPLETED', 'تکمیل‌شده'
        FAILED = 'FAILED', 'ناموفق'
        CANCELLED = 'CANCELLED', 'لغو شده'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='orders')
    plan = models.ForeignKey('subscriptions.Plan', on_delete=models.PROTECT, related_name='orders')
    original_amount = models.PositiveIntegerField()
    discount_amount = models.PositiveIntegerField(default=0)
    final_amount = models.PositiveIntegerField()
    currency = models.CharField(max_length=8, default='IRR')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    discount_code = models.ForeignKey(
        DiscountCode, null=True, blank=True, on_delete=models.SET_NULL, related_name='orders',
    )
    idempotency_key = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = 'سفارش'
        verbose_name_plural = 'سفارش‌ها'
        constraints = [
            models.UniqueConstraint(fields=['user', 'idempotency_key'], name='uniq_user_order_idempotency'),
        ]
        ordering = ['-created_at']


class CouponRedemption(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='coupon_redemptions')
    discount_code = models.ForeignKey(DiscountCode, on_delete=models.CASCADE, related_name='redemptions')
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name='redemption')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'مصرف کد تخفیف'
        verbose_name_plural = 'مصرف کدهای تخفیف'
        constraints = [
            models.UniqueConstraint(fields=['user', 'discount_code'], name='uniq_user_discount_redemption'),
        ]
