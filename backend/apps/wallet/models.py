from __future__ import annotations

import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, Q


class Wallet(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='wallet')
    available_balance = models.PositiveIntegerField(default=0, validators=[MinValueValidator(0)])
    reserved_balance = models.PositiveIntegerField(default=0, validators=[MinValueValidator(0)])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'کیف پول'
        verbose_name_plural = 'کیف پول‌ها'
        constraints = [
            CheckConstraint(condition=Q(available_balance__gte=0), name='wallet_available_nonneg'),
            CheckConstraint(condition=Q(reserved_balance__gte=0), name='wallet_reserved_nonneg'),
        ]

    def __str__(self) -> str:
        return f'Wallet<{self.user_id}> {self.available_balance}'

    @property
    def remaining_messages(self) -> int:
        cost = int(getattr(settings, 'TAX_COIN_MESSAGE_COST', 100))
        return self.available_balance // cost if cost else 0


class CoinTransaction(models.Model):
    class Type(models.TextChoices):
        INITIAL_FREE_GRANT = 'INITIAL_FREE_GRANT', 'هدیه ثبت‌نام'
        PRO_PLAN_GRANT = 'PRO_PLAN_GRANT', 'فعال‌سازی پلن حرفه‌ای'
        MESSAGE_RESERVATION = 'MESSAGE_RESERVATION', 'تکس کوین رزروشده'
        MESSAGE_CHARGE = 'MESSAGE_CHARGE', 'هزینه ارسال پیام'
        RESERVATION_RELEASE = 'RESERVATION_RELEASE', 'آزادسازی موجودی رزروشده'
        REFUND = 'REFUND', 'بازگشت تکس کوین'
        ADMIN_ADJUSTMENT = 'ADMIN_ADJUSTMENT', 'تعدیل مدیریتی'
        PLAN_BALANCE_ADJUSTMENT = 'PLAN_BALANCE_ADJUSTMENT', 'تعدیل موجودی پلن'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    wallet = models.ForeignKey(Wallet, on_delete=models.CASCADE, related_name='transactions')
    transaction_type = models.CharField(max_length=40, choices=Type.choices, db_index=True)
    amount = models.IntegerField()  # signed: credit positive, debit negative for available changes
    available_balance_before = models.PositiveIntegerField()
    available_balance_after = models.PositiveIntegerField()
    reserved_balance_before = models.PositiveIntegerField()
    reserved_balance_after = models.PositiveIntegerField()
    reference_id = models.CharField(max_length=64, blank=True, default='')
    idempotency_key = models.CharField(max_length=128)
    description = models.CharField(max_length=255, blank=True, default='')
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = 'تراکنش تکس کوین'
        verbose_name_plural = 'تراکنش‌های تکس کوین'
        constraints = [
            models.UniqueConstraint(fields=['wallet', 'idempotency_key'], name='uniq_wallet_tx_idempotency'),
        ]
        ordering = ['-created_at']

    def __str__(self) -> str:
        return f'{self.transaction_type}:{self.amount}'
