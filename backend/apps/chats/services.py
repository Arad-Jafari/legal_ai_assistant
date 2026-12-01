from __future__ import annotations

from django.db.models import Max

from apps.chats.models import Conversation


def title_from_question(text: str, limit: int = 60) -> str:
    cleaned = ' '.join((text or '').split())
    if not cleaned:
        return 'گفتگوی جدید'
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1] + '…'


def next_sequence(conversation: Conversation) -> int:
    current = conversation.messages.aggregate(m=Max('sequence'))['m'] or 0
    return current + 1
