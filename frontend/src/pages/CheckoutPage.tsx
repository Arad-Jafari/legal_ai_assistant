import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { AppShell } from '../components/AppShell'
import { useAuth } from '../hooks/useAuth'
import { formatNumberFa } from '../lib/format'
import { createUuidV4, UuidGenerationError } from '../lib/uuid'
import { api, type ApiError } from '../services/api'

type Preview = {
  plan: { code: string; name_fa: string; coin_allocation: number }
  original_amount: number
  discount_amount: number
  final_amount: number
  currency: string
  coupon_code: string | null
  upgrade_policy_fa: string
  payment_note_fa: string | null
}

export function CheckoutPage() {
  const { planCode = 'pro' } = useParams()
  const { refreshMe } = useAuth()
  const navigate = useNavigate()
  const [coupon, setCoupon] = useState('')
  const [preview, setPreview] = useState<Preview | null>(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [previewLoading, setPreviewLoading] = useState(false)
  const previewRequest = useRef(0)
  const checkoutRequest = useRef<{ planCode: string; couponCode: string | null; key: string } | null>(null)

  const loadPreview = async (code?: string) => {
    const requestId = ++previewRequest.current
    setError('')
    setMessage('')
    setPreview(null)
    setPreviewLoading(true)
    try {
      const data = await api<Preview>('/api/v1/checkout/preview/', {
        method: 'POST',
        json: { plan_code: planCode, coupon_code: code || undefined },
      })
      if (requestId !== previewRequest.current) return
      setPreview(data)
      if (code?.trim()) setMessage('کد تخفیف با موفقیت اعمال شد.')
    } catch (err) {
      if (requestId === previewRequest.current) setError((err as ApiError).message)
    } finally {
      if (requestId === previewRequest.current) setPreviewLoading(false)
    }
  }

  useEffect(() => {
    void loadPreview()
    return () => { previewRequest.current += 1 }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- reload when plan changes
  }, [planCode])

  const checkout = async () => {
    if (!preview || loading || previewLoading) return

    const couponCode = preview.coupon_code || null
    let request = checkoutRequest.current
    if (!request || request.planCode !== planCode || request.couponCode !== couponCode) {
      try {
        request = { planCode, couponCode, key: createUuidV4() }
        checkoutRequest.current = request
      } catch (err) {
        setError(
          err instanceof UuidGenerationError
            ? err.message
            : 'امکان ایجاد شناسه امن درخواست در این مرورگر وجود ندارد. از اتصال امن (HTTPS) استفاده کنید یا مرورگر را به‌روزرسانی کنید.',
        )
        return
      }
    }

    setLoading(true)
    setError('')
    try {
      const order = await api<{ status: string; message: string }>('/api/v1/orders/', {
        method: 'POST',
        json: {
          plan_code: planCode,
          coupon_code: couponCode || undefined,
          idempotency_key: request.key,
        },
      })
      await refreshMe()
      checkoutRequest.current = null
      setMessage(order.message || 'پلن حرفه‌ای شما با موفقیت فعال شد.')
      setTimeout(() => navigate('/chat'), 1200)
    } catch (err) {
      setError((err as ApiError).message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <AppShell title="تسویه و ارتقا">
      <main className="checkout-page page-enter mx-auto max-w-lg px-4 py-12" dir="rtl">
        <h1 className="mb-6 text-2xl font-bold">فعال‌سازی پلن حرفه‌ای</h1>
        {preview && (
          <div className="card-interactive space-y-3 p-6 text-sm">
            <p>پلن: {preview.plan.name_fa}</p>
            <p>تخصیص: {formatNumberFa(preview.plan.coin_allocation)} تکس کوین</p>
            <p>مبلغ اولیه: {formatNumberFa(preview.original_amount)}</p>
            <p>تخفیف: {formatNumberFa(preview.discount_amount)}</p>
            <p className="text-coin">مبلغ نهایی: {formatNumberFa(preview.final_amount)} {preview.currency === 'IRR' ? 'ریال' : preview.currency}</p>
            <p className="text-text-muted">{preview.upgrade_policy_fa}</p>
            {preview.payment_note_fa && <p className="text-danger">{preview.payment_note_fa}</p>}
          </div>
        )}
        <div className="checkout-coupon-row mt-4 flex gap-2">
          <input
            value={coupon}
            onChange={(e) => {
              setCoupon(e.target.value)
              previewRequest.current += 1
              checkoutRequest.current = null
              setPreview(null)
              setPreviewLoading(false)
              setMessage('')
              setError('')
            }}
            disabled={loading}
            placeholder="کد تخفیف خود را وارد کنید"
            aria-label="کد تخفیف"
            className="min-w-0 flex-1 rounded-xl border border-border bg-surface px-3 py-2.5 transition-colors duration-200 focus:border-accent"
          />
          <button type="button" disabled={previewLoading || loading} onClick={() => void loadPreview(coupon)} className="btn btn-outline shrink-0 px-4">
            {previewLoading ? 'در حال بررسی...' : 'اعمال کد'}
          </button>
        </div>
        {message && <p className="mt-3 text-sm text-accent-light" role="status">{message}</p>}
        {error && <p className="mt-3 text-sm text-danger" role="alert">{error}</p>}
        <button
          type="button"
          disabled={loading || previewLoading || !preview || (preview.final_amount > 0)}
          onClick={() => void checkout()}
          className="btn btn-primary mt-6 w-full py-3"
        >
          {loading ? 'در حال تأیید...' : 'تأیید و فعال‌سازی'}
        </button>
        {preview?.final_amount === 0 && preview?.plan && (
          <p className="mt-3 text-xs text-text-muted">
            پس از تأیید، موجودی کیف پول طبق سیاست ارتقا روی{' '}
            {formatNumberFa(preview.plan.coin_allocation)} تکس کوین تنظیم می‌شود.
          </p>
        )}
      </main>
    </AppShell>
  )
}
