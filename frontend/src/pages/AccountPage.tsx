import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AppShell } from '../components/AppShell'
import { CoinBalance } from '../components/CoinBalance'
import { useAuth } from '../hooks/useAuth'
import { formatDateFa, formatNumberFa } from '../lib/format'
import { api, apiList, type ApiError } from '../services/api'
import type { Plan } from '../types'

export function AccountPage() {
  const { user, refreshMe, logout } = useAuth()
  const [fullName, setFullName] = useState(user?.full_name || '')
  const [saved, setSaved] = useState(false)
  const [saving, setSaving] = useState(false)
  const [plans, setPlans] = useState<Plan[]>([])
  const [planError, setPlanError] = useState('')

  useEffect(() => {
    setFullName(user?.full_name || '')
  }, [user?.full_name])

  useEffect(() => {
    let cancelled = false
    void apiList<Plan>('/api/v1/plans/', { auth: false, label: 'فهرست پلن‌ها' })
      .then(({ items }) => {
        if (!cancelled) setPlans(items)
      })
      .catch((err: ApiError) => {
        if (!cancelled) setPlanError(err.message || 'بارگذاری پلن‌ها ناموفق بود.')
      })
    return () => {
      cancelled = true
    }
  }, [])

  const save = async () => {
    setSaving(true)
    setSaved(false)
    try {
      await api('/api/v1/auth/me/', { method: 'PATCH', json: { full_name: fullName } })
      await refreshMe()
      setSaved(true)
    } finally {
      setSaving(false)
    }
  }

  if (!user) return null

  const wallet = user.wallet
  const currentPlan = user.plan
  const isPro = currentPlan?.code === 'pro'

  return (
    <AppShell title="حساب کاربری">
      <div className="page-enter mx-auto w-full max-w-5xl px-4 py-8" data-testid="account-dashboard" dir="rtl">
        <header className="mb-8">
          <h1 className="text-2xl font-bold md:text-3xl">حساب کاربری</h1>
          <p className="mt-2 text-sm text-text-muted">
            مدیریت اطلاعات حساب، موجودی تکس کوین و اشتراک تکس یار
          </p>
        </header>

        <div className="grid gap-6 lg:grid-cols-2">
          <section className="account-card">
            <h2 className="account-card-title">اطلاعات کاربر</h2>
            <div className="mt-5 space-y-4">
              <div>
                <label htmlFor="name" className="mb-1.5 block text-sm text-text-muted">نام و نام خانوادگی</label>
                <input
                  id="name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full rounded-xl border border-border bg-bg px-3 py-2.5 transition-colors focus:border-accent"
                />
              </div>
              <div>
                <p className="mb-1 text-sm text-text-muted">ایمیل</p>
                <p className="ltr-isolate rounded-xl border border-border bg-bg-elevated/50 px-3 py-2.5 text-sm">
                  {user.email}
                </p>
              </div>
              <div>
                <p className="mb-1 text-sm text-text-muted">تاریخ عضویت</p>
                <p className="text-sm">{formatDateFa(user.date_joined)}</p>
              </div>
              <button type="button" onClick={() => void save()} disabled={saving} className="btn btn-primary px-4 py-2.5">
                {saving ? 'در حال ذخیره...' : 'ذخیره تغییرات'}
              </button>
              {saved && <p className="text-sm text-accent-light" role="status">تغییرات ذخیره شد.</p>}
            </div>
          </section>

          <section className="account-card">
            <h2 className="account-card-title">کیف پول و موجودی</h2>
            <div className="mt-5 space-y-4">
              <CoinBalance
                balance={wallet?.available_balance ?? 0}
                remainingMessages={wallet?.remaining_messages}
                planName={currentPlan?.name_fa}
              />
              <p className="text-sm text-text-muted">
                موجودی رزروشده: {formatNumberFa(wallet?.reserved_balance ?? 0)} تکس کوین
              </p>
              <p className="text-sm text-text-muted">
                هزینه هر پیام: {formatNumberFa(wallet?.message_cost ?? 100)} تکس کوین
              </p>
              <Link to="/wallet" className="btn btn-outline px-4 py-2.5 text-sm">
                مشاهده جزئیات کیف پول
              </Link>
            </div>
          </section>

          <section className="account-card lg:col-span-2">
            <h2 className="account-card-title">اشتراک و پلن‌ها</h2>
            <p className="mt-2 text-sm text-text-muted">
              پلن فعال: <span className="font-medium text-text">{currentPlan?.name_fa || '—'}</span>
              {currentPlan?.coin_allocation != null && (
                <> · تخصیص: {formatNumberFa(currentPlan.coin_allocation)} تکس کوین</>
              )}
            </p>
            {planError && <p className="mt-3 text-sm text-danger" role="alert">{planError}</p>}
            <div className="mt-5 grid gap-4 md:grid-cols-2">
              {plans.map((plan) => {
                const active = plan.code === currentPlan?.code
                return (
                  <article
                    key={plan.code}
                    className={`rounded-2xl border p-5 ${active ? 'border-accent/50 bg-accent-soft/40' : 'border-border bg-bg-elevated/40'}`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <h3 className="text-lg font-semibold">{plan.name_fa}</h3>
                      {active && (
                        <span className="rounded-full bg-accent/25 px-2.5 py-0.5 text-xs text-accent-light">
                          پلن فعلی
                        </span>
                      )}
                    </div>
                    <p className="mt-2 text-coin">{formatNumberFa(plan.coin_allocation)} تکس کوین</p>
                    <p className="text-sm text-text-muted">{formatNumberFa(plan.message_capacity)} پیام</p>
                    <ul className="mt-3 space-y-1.5 text-sm text-text-muted">
                      <li>دسترسی به دستیار هوشمند</li>
                      <li>تاریخچه گفتگوها</li>
                      <li>مشاهده منابع حقوقی</li>
                      <li>هزینه هر پیام: {formatNumberFa(plan.message_cost)} تکس کوین</li>
                    </ul>
                    {plan.code === 'pro' && !isPro && (
                      <Link to="/checkout/pro" className="btn btn-primary mt-5 px-4 py-2.5 text-sm">
                        ارتقا به پلن حرفه‌ای
                      </Link>
                    )}
                    {plan.code === 'pro' && isPro && (
                      <p className="mt-5 text-sm text-text-muted">
                        پلن حرفه‌ای فعال است. کاهش سطح اشتراک در این نسخه پشتیبانی نمی‌شود.
                      </p>
                    )}
                    {plan.code === 'free' && isPro && (
                      <p className="mt-5 text-sm text-text-muted">
                        بازگشت به پلن رایگان از طریق رابط کاربری در دسترس نیست.
                      </p>
                    )}
                  </article>
                )
              })}
            </div>
            <p className="mt-4 text-xs leading-6 text-text-muted">
              برای محیط توسعه می‌توانید از کد تخفیف <span className="ltr-isolate font-medium text-coin">BATAX100</span> در
              صفحه تسویه استفاده کنید. قوانین تمدید خودکار یا انقضا در این نسخه تعریف نشده‌اند.
            </p>
          </section>

          <section className="account-card lg:col-span-2">
            <h2 className="account-card-title">امنیت و خروج</h2>
            <p className="mt-3 text-sm leading-7 text-text-muted">
              نشست شما با JWT محافظت می‌شود. رمز عبور به‌صورت امن ذخیره شده و در پاسخ‌های API برگردانده نمی‌شود.
              تغییر رمز عبور در این نسخه از رابط کاربری ارائه نشده است.
            </p>
            <button
              type="button"
              className="btn btn-outline mt-5 border-danger/40 px-4 py-2.5 text-danger hover:bg-danger-soft"
              onClick={() => {
                if (window.confirm('از حساب کاربری خارج می‌شوید؟')) void logout()
              }}
            >
              خروج از حساب کاربری
            </button>
          </section>
        </div>
      </div>
    </AppShell>
  )
}
