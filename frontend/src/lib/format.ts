export const formatNumberFa = (value: number) =>
  new Intl.NumberFormat('fa-IR').format(value)

export const formatDateFa = (value: string | Date) =>
  new Intl.DateTimeFormat('fa-IR-u-ca-persian', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(typeof value === 'string' ? new Date(value) : value)

export const STATUS_FA: Record<string, string> = {
  ANSWERED: 'پاسخ داده شد',
  PARTIAL_EVIDENCE: 'پاسخ بر اساس اطلاعات محدود',
  INSUFFICIENT_EVIDENCE: 'اطلاعات کافی در دسترس نیست',
  CLARIFICATION_REQUIRED: 'نیاز به توضیح بیشتر',
  PROVIDER_ERROR: 'ارتباط با سرویس هوش مصنوعی برقرار نشد',
  INVALID_CITATIONS: 'امکان ارائه پاسخ معتبر وجود ندارد',
  AUTHORIZATION_REQUIRED: 'برای ادامه وارد حساب کاربری شوید',
  INSUFFICIENT_COINS: 'موجودی تکس کوین شما کافی نیست',
  KNOWLEDGE_BASE_UNAVAILABLE: 'پایگاه دانش در دسترس نیست',
}
