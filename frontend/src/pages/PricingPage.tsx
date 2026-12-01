import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AppShell } from '../components/AppShell'
import { PublicHeader } from '../components/PublicHeader'
import { useAuth } from '../hooks/useAuth'
import { formatNumberFa } from '../lib/format'
import { apiList, type ApiError } from '../services/api'
import type { Plan } from '../types'

function PricingContent({ plans, loading, error, authenticated }: {
  plans: Plan[]
  loading: boolean
  error: string
  authenticated: boolean
}) {
  return (
    <main className="page-enter mx-auto max-w-5xl px-4 py-12" dir="rtl">
      <h1 className="text-center text-3xl font-bold">پلن مناسب خود را انتخاب کنید</h1>
      <p className="mt-2 text-center text-text-muted">تکس یار، دسترسی ساده‌تر به اطلاعات حقوقی و مالی</p>
      {loading && <p className="mt-8 text-center text-text-muted">در حال بارگذاری...</p>}
      {error && <p className="mt-8 text-center text-sm text-danger" role="alert">{error}</p>}
      <div className="mt-10 grid gap-6 md:grid-cols-2">
        {plans.map((plan, idx) => (
          <article
            key={plan.code}
            className={`card-interactive p-6 ${idx === 0 ? 'stagger-1' : 'stagger-2'} page-enter`}
          >
            <h2 className="text-2xl font-bold">{plan.name_fa}</h2>
            <p className="mt-2 text-coin">{formatNumberFa(plan.coin_allocation)} تکس کوین</p>
            <p className="text-text-muted">{formatNumberFa(plan.message_capacity)} پیام</p>
            <ul className="mt-4 space-y-2 text-sm text-text-muted">
              <li>دسترسی به دستیار هوشمند</li>
              <li>تاریخچه گفتگوها</li>
              <li>مشاهده منابع حقوقی</li>
              <li>هزینه هر پیام: {formatNumberFa(plan.message_cost)} تکس کوین</li>
            </ul>
            {plan.price_is_demonstration && (
              <p className="mt-3 text-xs text-text-muted">قیمت نمایشی توسعه — درگاه پرداخت واقعی فعال نیست.</p>
            )}
            <Link
              to={
                plan.code === 'free'
                  ? (authenticated ? '/chat' : '/register')
                  : (authenticated ? '/checkout/pro' : '/login')
              }
              className="btn btn-primary mt-6 px-4 py-2 text-sm"
            >
              {plan.code === 'free'
                ? (authenticated ? 'ادامه با پلن رایگان' : 'شروع رایگان')
                : 'ارتقا به پلن حرفه‌ای'}
            </Link>
          </article>
        ))}
      </div>
    </main>
  )
}

export function PricingPage() {
  const { user } = useAuth()
  const [plans, setPlans] = useState<Plan[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    void apiList<Plan>('/api/v1/plans/', { auth: false, label: 'فهرست پلن‌ها' })
      .then(({ items }) => {
        if (!cancelled) setPlans(items)
      })
      .catch((err: ApiError) => {
        if (!cancelled) {
          setPlans([])
          setError(err.message || 'بارگذاری تعرفه‌ها ناموفق بود.')
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  if (user) {
    return (
      <AppShell title="تعرفه‌ها">
        <PricingContent plans={plans} loading={loading} error={error} authenticated />
      </AppShell>
    )
  }

  return (
    <div className="min-h-screen">
      <PublicHeader />
      <PricingContent plans={plans} loading={loading} error={error} authenticated={false} />
    </div>
  )
}
