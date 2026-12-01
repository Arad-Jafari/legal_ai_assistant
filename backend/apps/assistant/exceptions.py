from __future__ import annotations

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from apps.assistant.services import AssistantServiceError
from apps.billing.services import BillingError
from apps.wallet.services import WalletError


def persian_exception_handler(exc, context):
    if isinstance(exc, (AssistantServiceError, BillingError, WalletError)):
        http_status = getattr(exc, 'http_status', status.HTTP_400_BAD_REQUEST)
        if isinstance(exc, WalletError) and exc.code == 'INSUFFICIENT_COINS':
            http_status = status.HTTP_402_PAYMENT_REQUIRED
        return Response(
            {'code': exc.code, 'message': exc.message, 'details': getattr(exc, 'details', {}) or {}},
            status=http_status,
        )
    response = exception_handler(exc, context)
    if response is not None:
        detail = response.data
        message = 'درخواست نامعتبر است.'
        if isinstance(detail, dict):
            if 'detail' in detail:
                raw = detail['detail']
                message = str(raw) if not _looks_english_tech(str(raw)) else _map_drf_detail(str(raw))
            else:
                message = 'اطلاعات ارسالی معتبر نیست.'
        elif isinstance(detail, list) and detail:
            message = 'اطلاعات ارسالی معتبر نیست.'
        response.data = {
            'code': _code_for_status(response.status_code),
            'message': message,
            'details': detail if isinstance(detail, dict) else {'errors': detail},
        }
    return response


def _looks_english_tech(text: str) -> bool:
    return any(token in text.lower() for token in ('authentication', 'credentials', 'permission', 'not found'))


def _map_drf_detail(text: str) -> str:
    lower = text.lower()
    if 'authentication' in lower or 'credentials' in lower:
        return 'برای ادامه وارد حساب کاربری شوید.'
    if 'permission' in lower:
        return 'اجازه دسترسی به این منبع را ندارید.'
    if 'not found' in lower:
        return 'منبع مورد نظر یافت نشد.'
    return 'درخواست نامعتبر است.'


def _code_for_status(code: int) -> str:
    return {
        400: 'BAD_REQUEST',
        401: 'AUTHORIZATION_REQUIRED',
        403: 'FORBIDDEN',
        404: 'NOT_FOUND',
        405: 'METHOD_NOT_ALLOWED',
        409: 'CONFLICT',
        429: 'RATE_LIMITED',
        500: 'INTERNAL_ERROR',
    }.get(code, 'ERROR')
