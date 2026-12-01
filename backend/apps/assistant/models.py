from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class AIRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'در انتظار'
        RUNNING = 'RUNNING', 'در حال اجرا'
        COMPLETED = 'COMPLETED', 'تکمیل‌شده'
        FAILED = 'FAILED', 'ناموفق'
        RELEASED = 'RELEASED', 'آزادشده'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_requests')
    conversation = models.ForeignKey('chats.Conversation', on_delete=models.CASCADE, related_name='ai_requests')
    user_message = models.ForeignKey(
        'chats.Message', null=True, blank=True, on_delete=models.SET_NULL, related_name='originating_requests',
    )
    assistant_message = models.ForeignKey(
        'chats.Message', null=True, blank=True, on_delete=models.SET_NULL, related_name='fulfilling_requests',
    )
    idempotency_key = models.CharField(max_length=128)
    question = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    rag_status = models.CharField(max_length=40, blank=True, default='')
    reserved_coins = models.PositiveIntegerField(default=0)
    charged_coins = models.PositiveIntegerField(default=0)
    error_code = models.CharField(max_length=64, blank=True, default='')
    error_message_fa = models.CharField(max_length=255, blank=True, default='')
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    response_payload = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = 'درخواست هوش مصنوعی'
        verbose_name_plural = 'درخواست‌های هوش مصنوعی'
        constraints = [
            models.UniqueConstraint(fields=['user', 'idempotency_key'], name='uniq_user_ai_idempotency'),
        ]
        indexes = [models.Index(fields=['status', 'lease_expires_at'])]


class AIUsageRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ai_request = models.OneToOneField(AIRequest, on_delete=models.CASCADE, related_name='usage')
    embedding_model = models.CharField(max_length=128, blank=True, default='')
    generation_model = models.CharField(max_length=128, blank=True, default='')
    embedding_requests = models.PositiveIntegerField(default=0)
    generation_requests = models.PositiveIntegerField(default=0)
    embedding_tokens = models.IntegerField(null=True, blank=True)
    generation_input_tokens = models.IntegerField(null=True, blank=True)
    generation_output_tokens = models.IntegerField(null=True, blank=True)
    usage_complete = models.BooleanField(default=False)
    total_duration_seconds = models.FloatField(null=True, blank=True)
    estimated_cost = models.FloatField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
