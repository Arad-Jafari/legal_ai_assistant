from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class Conversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='conversations')
    title = models.CharField(max_length=120, default='گفتگوی جدید')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        verbose_name = 'گفتگو'
        verbose_name_plural = 'گفتگوها'
        ordering = ['-updated_at']
        indexes = [models.Index(fields=['user', '-updated_at'])]

    def soft_delete(self):
        from django.utils import timezone
        self.deleted_at = timezone.now()
        self.save(update_fields=['deleted_at', 'updated_at'])


class Message(models.Model):
    class Role(models.TextChoices):
        USER = 'user', 'کاربر'
        ASSISTANT = 'assistant', 'دستیار'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=16, choices=Role.choices)
    content = models.TextField()
    status = models.CharField(max_length=40, blank=True, default='')
    sequence = models.PositiveIntegerField()
    request_id = models.UUIDField(null=True, blank=True, db_index=True)
    charged_coins = models.PositiveIntegerField(default=0)
    warnings = models.JSONField(default=list, blank=True)
    limitations = models.JSONField(default=list, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'پیام'
        verbose_name_plural = 'پیام‌ها'
        ordering = ['sequence', 'created_at']
        constraints = [
            models.UniqueConstraint(fields=['conversation', 'sequence'], name='uniq_conversation_sequence'),
        ]


class MessageCitation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='citations')
    source_id = models.CharField(max_length=32)
    record_id = models.CharField(max_length=128)
    law_name = models.CharField(max_length=255, blank=True, default='')
    instrument_label = models.CharField(max_length=255, blank=True, default='')
    article_number = models.CharField(max_length=64, blank=True, default='')
    article_label = models.CharField(max_length=128, blank=True, default='')
    page_start = models.IntegerField(null=True, blank=True)
    page_end = models.IntegerField(null=True, blank=True)
    source_file = models.CharField(max_length=255, blank=True, default='')
    source_url = models.URLField(blank=True, default='')
    source_version = models.CharField(max_length=64, blank=True, default='')
    legal_status = models.CharField(max_length=64, blank=True, default='')
    requires_review = models.BooleanField(default=True)
    review_flags = models.CharField(max_length=255, blank=True, default='')
    citation_label = models.CharField(max_length=255, blank=True, default='')

    class Meta:
        verbose_name = 'ارجاع'
        verbose_name_plural = 'ارجاعات'
        ordering = ['source_id']
