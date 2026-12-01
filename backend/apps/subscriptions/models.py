from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class Plan(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.SlugField(unique=True, max_length=32)
    name_fa = models.CharField(max_length=100)
    description_fa = models.TextField(blank=True, default='')
    coin_allocation = models.PositiveIntegerField()
    message_cost = models.PositiveIntegerField(default=100)
    price_minor_units = models.PositiveIntegerField(default=0)
    currency = models.CharField(max_length=8, default='IRR')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'پلن'
        verbose_name_plural = 'پلن‌ها'

    def __str__(self) -> str:
        return self.name_fa


class PlanActivation(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'فعال'
        SUPERSEDED = 'SUPERSEDED', 'جایگزین شده'
        CANCELLED = 'CANCELLED', 'لغو شده'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='plan_activations')
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name='activations')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    activated_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    source_order_id = models.UUIDField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'فعال‌سازی پلن'
        verbose_name_plural = 'فعال‌سازی‌های پلن'
        constraints = [
            models.UniqueConstraint(
                fields=['user'],
                condition=models.Q(status='ACTIVE'),
                name='uniq_active_plan_per_user',
            ),
            models.UniqueConstraint(
                fields=['source_order_id'],
                condition=models.Q(source_order_id__isnull=False),
                name='uniq_activation_per_order',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.user_id}:{self.plan.code}:{self.status}'
