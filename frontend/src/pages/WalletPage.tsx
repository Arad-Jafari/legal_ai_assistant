import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AppShell } from '../components/AppShell'
import { CoinBalance } from '../components/CoinBalance'
import { formatDateFa, formatNumberFa } from '../lib/format'
import { api, apiList, type ApiError } from '../services/api'
import type { Wallet } from '../types'

type Tx = {
  id: string
  description: string
  amount: number
  available_balance_after: number
  created_at: string
}

export function WalletPage() {
  const [wallet, setWallet] = useState<Wallet | null>(null)
  const [txs, setTxs] = useState<Tx[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    setError('')
    void Promise.all([
      api<Wallet>('/api/v1/wallet/'),
      apiList<Tx>('/api/v1/wallet/transactions/', { label: 'تراکنش‌های کیف پول' }),
    ])
      .then(([walletData, txList]) => {
        if (cancelled) return
        setWallet(walletData)
        setTxs(txList.items)
      })
      .catch((err: ApiError) => {
        if (!cancelled) setError(err.message || 'بارگذاری کیف پول ناموفق بود.')
      })
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <AppShell title="کیف پول">
      <div className="page-enter mx-auto w-full max-w-4xl px-4 py-8" dir="rtl">
        <header className="mb-8">
          <h1 className="text-2xl font-bold md:text-3xl">کیف پول من</h1>
          <p className="mt-2 text-sm text-text-muted">موجودی واقعی تکس کوین و تاریخچه دفترکل</p>
        </header>

        {error && <p className="mb-4 text-sm text-danger" role="alert">{error}</p>}

        {wallet && (
          <div className="mb-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="account-card sm:col-span-2 lg:col-span-1">
              <p className="text-sm text-text-muted">موجودی قابل استفاده</p>
              <div className="mt-3">
                <CoinBalance
                  balance={wallet.available_balance}
                  remainingMessages={wallet.remaining_messages}
                  planName={wallet.plan?.name_fa}
                />
              </div>
            </div>
            <div className="account-card">
              <p className="text-sm text-text-muted">موجودی رزروشده</p>
              <p className="mt-3 text-xl font-semibold text-coin">
                {formatNumberFa(wallet.reserved_balance)}
              </p>
            </div>
            <div className="account-card">
              <p className="text-sm text-text-muted">پلن فعال</p>
              <p className="mt-3 text-lg font-semibold">{wallet.plan?.name_fa || '—'}</p>
              <Link to="/account" className="mt-3 inline-block text-sm text-accent-light">
                مدیریت اشتراک
              </Link>
            </div>
          </div>
        )}

        <h2 className="mb-4 text-lg font-medium">تاریخچه تراکنش‌ها</h2>
        <div className="space-y-2">
          {txs.length === 0 && !error && (
            <p className="rounded-xl border border-dashed border-border px-4 py-6 text-sm text-text-muted">
              تراکنشی ثبت نشده است.
            </p>
          )}
          {txs.map((tx) => (
            <div key={tx.id} className="card-interactive flex items-center justify-between gap-4 px-4 py-3 text-sm">
              <div className="min-w-0 text-right">
                <p className="truncate font-medium">{tx.description}</p>
                <p className="text-xs text-text-muted">{formatDateFa(tx.created_at)}</p>
                <p className="mt-1 text-xs text-text-muted">
                  موجودی پس از تراکنش: {formatNumberFa(tx.available_balance_after)}
                </p>
              </div>
              <p className={`shrink-0 text-base font-semibold ${tx.amount >= 0 ? 'text-accent-light' : 'text-danger'}`}>
                {tx.amount >= 0 ? '+' : ''}{formatNumberFa(tx.amount)}
              </p>
            </div>
          ))}
        </div>
      </div>
    </AppShell>
  )
}
