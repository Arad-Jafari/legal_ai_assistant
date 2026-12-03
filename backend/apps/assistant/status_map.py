"""Map RAG statuses to Persian user-facing labels and billing decisions."""
from __future__ import annotations

STATUS_FA = {
    'ANSWERED': 'پاسخ داده شد',
    'PARTIAL_EVIDENCE': 'پاسخ بر اساس اطلاعات محدود',
    'INSUFFICIENT_EVIDENCE': 'اطلاعات کافی در دسترس نیست',
    'CLARIFICATION_REQUIRED': 'نیاز به توضیح بیشتر',
    'PROVIDER_ERROR': 'سرویس هوش مصنوعی در مهلت مقرر پاسخ نداد یا ارتباط برقرار نشد؛ می‌توانید دوباره تلاش کنید. درخواست ناموفق شارژ نمی‌شود.',
    'INVALID_CITATIONS': 'امکان ارائه پاسخ معتبر وجود ندارد',
    'AUTHORIZATION_REQUIRED': 'برای ادامه وارد حساب کاربری شوید',
    'INSUFFICIENT_COINS': 'موجودی تکس کوین شما کافی نیست',
    'INVALID_REQUEST': 'درخواست نامعتبر است',
    'CONFIGURATION_ERROR': 'پیکربندی سرویس کامل نیست',
    'RETRIEVAL_ERROR': 'بازیابی منابع با خطا مواجه شد',
    'INVALID_RESPONSE': 'پاسخ دریافتی قابل پردازش نبود',
    'INCOMPLETE_GENERATION': 'پاسخ ناقص دریافت شد',
    'UPSTREAM_FAILURE': 'خطا در سرویس بالادستی',
    'INTERNAL_ERROR': 'خطای داخلی رخ داد',
    'CONTEXT_ERROR': 'ساخت زمینه حقوقی با خطا مواجه شد',
    'KNOWLEDGE_BASE_UNAVAILABLE': 'پایگاه دانش در دسترس نیست',
}

KNOWLEDGE_BASE_UNAVAILABLE_FA = (
    'در حال حاضر دسترسی به پایگاه دانش حقوقی امکان‌پذیر نیست. لطفاً بعداً دوباره تلاش کنید.'
)

BILLABLE_STATUSES = frozenset({'ANSWERED', 'PARTIAL_EVIDENCE'})


def status_label_fa(status: str) -> str:
    return STATUS_FA.get(status, 'وضعیت نامشخص')


def is_billable(status: str, answer: str | None) -> bool:
    if status not in BILLABLE_STATUSES:
        return False
    return bool(answer and answer.strip())
