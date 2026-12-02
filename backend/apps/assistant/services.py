"""Message submission: reserve → RAG (no DB lock) → finalize."""
from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.assistant.models import AIRequest, AIUsageRecord
from apps.assistant.rag_service import ask_legal_question
from apps.assistant.status_map import KNOWLEDGE_BASE_UNAVAILABLE_FA, is_billable, status_label_fa
from apps.chats.models import Conversation, Message, MessageCitation
from apps.chats.services import next_sequence, title_from_question
from apps.wallet.services import (
    WalletError,
    finalize_message_charge,
    release_reservation,
    reserve_message_coins,
    wallet_snapshot,
)

logger = logging.getLogger('batax')


class AssistantServiceError(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None, http_status: int = 400):
        self.code = code
        self.message = message
        self.details = details or {}
        self.http_status = http_status
        super().__init__(message)


def _daily_limit_ok(user) -> bool:
    start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
    count = AIRequest.objects.filter(user=user, created_at__gte=start).count()
    return count < settings.DAILY_AI_REQUEST_LIMIT


def submit_message(user, *, conversation_id, content: str, idempotency_key: str) -> dict:
    content = (content or '').strip()
    if not content:
        raise AssistantServiceError('INVALID_REQUEST', 'متن پیام نمی‌تواند خالی باشد.')
    if len(content) > settings.RAG_MAX_QUERY_CHARS:
        raise AssistantServiceError(
            'INVALID_REQUEST',
            f'طول پیام بیش از حد مجاز ({settings.RAG_MAX_QUERY_CHARS} نویسه) است.',
        )
    if not _daily_limit_ok(user):
        raise AssistantServiceError(
            'RATE_LIMITED',
            'به سقف تعداد درخواست‌های روزانه رسیده‌اید. لطفاً بعداً تلاش کنید.',
            http_status=429,
        )

    existing = AIRequest.objects.filter(user=user, idempotency_key=idempotency_key).first()
    if existing:
        if existing.question != content or str(existing.conversation_id) != str(conversation_id):
            raise AssistantServiceError(
                'IDEMPOTENCY_CONFLICT',
                'کلید یکتای درخواست با محتوای متفاوت قبلاً استفاده شده است.',
                http_status=409,
            )
        return serialize_ai_request(existing)

    conversation = Conversation.objects.filter(
        id=conversation_id, user=user, deleted_at__isnull=True,
    ).first()
    if conversation is None:
        raise AssistantServiceError('NOT_FOUND', 'گفتگو یافت نشد.', http_status=404)

    ai_request = _reserve_and_create(user, conversation, content, idempotency_key)
    return _execute_and_finalize(ai_request)


@transaction.atomic
def _reserve_and_create(user, conversation, content, idempotency_key) -> AIRequest:
    existing = AIRequest.objects.select_for_update().filter(
        user=user, idempotency_key=idempotency_key,
    ).first()
    if existing:
        return existing
    cost = settings.TAX_COIN_MESSAGE_COST
    try:
        reserve_message_coins(
            user, amount=cost, idempotency_key=f'reserve:{idempotency_key}',
            reference_id=idempotency_key,
        )
    except WalletError as error:
        raise AssistantServiceError(error.code, error.message, error.details, http_status=402) from error

    seq = next_sequence(conversation)
    user_message = Message.objects.create(
        conversation=conversation,
        role=Message.Role.USER,
        content=content,
        status='SUBMITTED',
        sequence=seq,
    )
    if conversation.title == 'گفتگوی جدید':
        conversation.title = title_from_question(content)
    conversation.updated_at = timezone.now()
    conversation.save(update_fields=['title', 'updated_at'])

    lease = timezone.now() + timedelta(minutes=settings.RAG_STALE_REQUEST_MINUTES)
    return AIRequest.objects.create(
        user=user,
        conversation=conversation,
        user_message=user_message,
        idempotency_key=idempotency_key,
        question=content,
        status=AIRequest.Status.PENDING,
        reserved_coins=cost,
        lease_expires_at=lease,
    )


def _execute_and_finalize(ai_request: AIRequest) -> dict:
    with transaction.atomic():
        locked = AIRequest.objects.select_for_update().get(pk=ai_request.pk)
        if locked.status in {AIRequest.Status.COMPLETED, AIRequest.Status.FAILED, AIRequest.Status.RELEASED}:
            return serialize_ai_request(locked)
        locked.status = AIRequest.Status.RUNNING
        locked.started_at = timezone.now()
        locked.lease_expires_at = timezone.now() + timedelta(minutes=settings.RAG_STALE_REQUEST_MINUTES)
        locked.save(update_fields=['status', 'started_at', 'lease_expires_at', 'updated_at'])

    try:
        response = ask_legal_question(locked.question)
    except Exception:  # noqa: BLE001
        logger.exception('rag_failed request_id=%s', locked.id)
        return _fail_and_release(locked, 'KNOWLEDGE_BASE_UNAVAILABLE', KNOWLEDGE_BASE_UNAVAILABLE_FA)

    return _persist_response(locked.id, response)


@transaction.atomic
def _persist_response(request_id, response) -> dict:
    locked = AIRequest.objects.select_for_update().select_related('conversation', 'user').get(pk=request_id)
    if locked.status in {AIRequest.Status.COMPLETED, AIRequest.Status.FAILED, AIRequest.Status.RELEASED}:
        return serialize_ai_request(locked)

    rag_status = getattr(response, 'status', 'INTERNAL_ERROR')
    answer = getattr(response, 'answer', None)
    clarification = getattr(response, 'clarification_question', None)
    content = answer or clarification or status_label_fa(rag_status)
    warnings = list(getattr(response, 'warnings', None) or [])
    limitations = list(getattr(response, 'limitations', None) or [])
    billable = is_billable(rag_status, answer)
    cost = locked.reserved_coins or settings.TAX_COIN_MESSAGE_COST

    seq = next_sequence(locked.conversation)
    assistant_message = Message.objects.create(
        conversation=locked.conversation,
        role=Message.Role.ASSISTANT,
        content=content if billable or clarification or answer else status_label_fa(rag_status),
        status=rag_status,
        sequence=seq,
        request_id=locked.id,
        charged_coins=cost if billable else 0,
        warnings=warnings,
        limitations=limitations,
        metadata={
            'status_fa': status_label_fa(rag_status),
            'cited_source_ids': list(getattr(response, 'cited_source_ids', None) or []),
        },
    )
    if billable or answer:
        for src in getattr(response, 'sources', None) or []:
            MessageCitation.objects.create(
                message=assistant_message,
                source_id=src.source_id,
                record_id=src.record_id,
                law_name=src.law_name or '',
                instrument_label=src.instrument_label or '',
                article_number=src.article_number or '',
                article_label=src.article_label or '',
                page_start=src.page_start,
                page_end=src.page_end,
                source_file=(src.source_file or '').split('\\')[-1].split('/')[-1],
                source_url=src.source_url or '',
                source_version=src.source_version or '',
                legal_status=src.legal_status or '',
                requires_review=bool(src.requires_review) if src.requires_review is not None else True,
                review_flags=src.review_flags or '',
                citation_label=src.citation_label or '',
            )

    usage = getattr(response, 'usage', None)
    timings = getattr(response, 'timings', None)
    AIUsageRecord.objects.update_or_create(
        ai_request=locked,
        defaults=dict(
            embedding_model=(usage.embedding.requested_model if usage and usage.embedding else '') or '',
            generation_model=(usage.generation.requested_model if usage and usage.generation else '') or '',
            embedding_requests=(usage.embedding.logical_api_requests if usage and usage.embedding else 0) or 0,
            generation_requests=(usage.generation.logical_api_requests if usage and usage.generation else 0) or 0,
            embedding_tokens=usage.available_embedding_tokens if usage else None,
            generation_input_tokens=usage.available_generation_input_tokens if usage else None,
            generation_output_tokens=usage.available_generation_output_tokens if usage else None,
            usage_complete=bool(usage.usage_complete) if usage else False,
            total_duration_seconds=timings.total_pipeline_seconds if timings else None,
        ),
    )

    if billable:
        finalize_message_charge(
            locked.user, amount=cost, idempotency_key=f'charge:{locked.idempotency_key}',
            reference_id=str(locked.id),
        )
        locked.charged_coins = cost
        locked.status = AIRequest.Status.COMPLETED
    else:
        release_reservation(
            locked.user, amount=cost, idempotency_key=f'release:{locked.idempotency_key}',
            reference_id=str(locked.id),
        )
        locked.charged_coins = 0
        locked.status = AIRequest.Status.COMPLETED if rag_status in {
            'INSUFFICIENT_EVIDENCE', 'CLARIFICATION_REQUIRED',
        } else AIRequest.Status.FAILED
        locked.error_code = '' if locked.status == AIRequest.Status.COMPLETED else rag_status
        locked.error_message_fa = '' if locked.status == AIRequest.Status.COMPLETED else status_label_fa(rag_status)

    locked.rag_status = rag_status
    locked.assistant_message = assistant_message
    locked.completed_at = timezone.now()
    locked.response_payload = {
        'status': rag_status,
        'status_fa': status_label_fa(rag_status),
        'billable': billable,
    }
    locked.save()
    locked.conversation.updated_at = timezone.now()
    locked.conversation.save(update_fields=['updated_at'])
    return serialize_ai_request(locked)


@transaction.atomic
def _fail_and_release(ai_request: AIRequest, code: str, message_fa: str) -> dict:
    locked = AIRequest.objects.select_for_update().get(pk=ai_request.pk)
    if locked.status in {AIRequest.Status.COMPLETED, AIRequest.Status.FAILED, AIRequest.Status.RELEASED}:
        return serialize_ai_request(locked)
    cost = locked.reserved_coins or settings.TAX_COIN_MESSAGE_COST
    release_reservation(
        locked.user, amount=cost, idempotency_key=f'release:{locked.idempotency_key}',
        reference_id=str(locked.id),
    )
    sequence = next_sequence(locked.conversation)
    assistant_message = Message.objects.create(
        conversation=locked.conversation,
        role=Message.Role.ASSISTANT,
        content=message_fa,
        status=code,
        sequence=sequence,
        request_id=locked.id,
        charged_coins=0,
        metadata={'infrastructure_failure': True},
    )
    locked.conversation.updated_at = timezone.now()
    locked.conversation.save(update_fields=['updated_at'])
    locked.status = AIRequest.Status.FAILED
    locked.error_code = code
    locked.error_message_fa = message_fa
    locked.rag_status = code
    locked.charged_coins = 0
    locked.assistant_message = assistant_message
    locked.completed_at = timezone.now()
    locked.save()
    return serialize_ai_request(locked)


def serialize_ai_request(ai_request: AIRequest) -> dict:
    ai_request.refresh_from_db()
    wallet = ai_request.user.wallet
    wallet.refresh_from_db()
    message = None
    if ai_request.assistant_message_id:
        msg = ai_request.assistant_message
        message = {
            'id': str(msg.id),
            'role': msg.role,
            'content': msg.content,
            'status': msg.status,
            'status_fa': status_label_fa(msg.status) if msg.status else '',
            'warnings': msg.warnings,
            'limitations': msg.limitations,
            'charged_coins': msg.charged_coins,
            'sources': [
                {
                    'source_id': c.source_id,
                    'record_id': c.record_id,
                    'law_name': c.law_name,
                    'instrument_label': c.instrument_label,
                    'article_label': c.article_label,
                    'article_number': c.article_number,
                    'page_start': c.page_start,
                    'page_end': c.page_end,
                    'source_url': c.source_url,
                    'legal_status': c.legal_status,
                    'requires_review': c.requires_review,
                    'citation_label': c.citation_label,
                }
                for c in msg.citations.all()
            ],
        }
    return {
        'request_id': str(ai_request.id),
        'status': ai_request.status,
        'rag_status': ai_request.rag_status,
        'rag_status_fa': status_label_fa(ai_request.rag_status) if ai_request.rag_status else '',
        'conversation_id': str(ai_request.conversation_id),
        'message': message,
        'wallet': wallet_snapshot(wallet),
        'charged_coins': ai_request.charged_coins,
        'error_code': ai_request.error_code,
        'error_message': ai_request.error_message_fa,
    }


@transaction.atomic
def recover_stale_reservations(*, older_than_minutes: int | None = None) -> int:
    minutes = older_than_minutes or settings.RAG_STALE_REQUEST_MINUTES
    cutoff = timezone.now() - timedelta(minutes=minutes)
    stale = AIRequest.objects.select_for_update().filter(
        status__in=[AIRequest.Status.PENDING, AIRequest.Status.RUNNING],
        lease_expires_at__lt=timezone.now(),
        created_at__lt=cutoff,
    )
    count = 0
    for req in stale:
        try:
            release_reservation(
                req.user, amount=req.reserved_coins or settings.TAX_COIN_MESSAGE_COST,
                idempotency_key=f'release:{req.idempotency_key}',
                reference_id=str(req.id),
            )
        except WalletError:
            continue
        req.status = AIRequest.Status.RELEASED
        req.error_code = 'STALE_RECOVERY'
        req.error_message_fa = 'درخواست منقضی شد و موجودی رزروشده آزاد گردید.'
        req.completed_at = timezone.now()
        req.save()
        count += 1
    return count
