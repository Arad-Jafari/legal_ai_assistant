import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { BaTaxLogo } from '../components/BaTaxLogo'
import { PublicHeader } from '../components/PublicHeader'
import { useAuth } from '../hooks/useAuth'
import type { ApiError } from '../services/api'

export function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (!email.trim()) return setError('لطفاً ایمیل خود را وارد کنید.')
    if (!password) return setError('رمز عبور خود را وارد کنید.')
    setLoading(true)
    try {
      await login(email.trim(), password)
      const from = (location.state as { from?: string } | null)?.from || '/chat'
      navigate(from)
    } catch (err) {
      const apiErr = err as ApiError
      setError(apiErr.message || 'ایمیل یا رمز عبور واردشده صحیح نیست.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen">
      <PublicHeader />
      <main className="page-enter mx-auto max-w-md px-4 py-12">
        <div className="mb-6 flex flex-col items-center text-center">
          <BaTaxLogo size={52} />
          <h1 className="mt-4 text-2xl font-bold">ورود به تکس یار</h1>
        </div>
        <form onSubmit={submit} className="space-y-4 rounded-2xl border border-border bg-surface/90 p-6 shadow-soft">
          <div>
            <label htmlFor="email" className="mb-1 block text-sm">ایمیل</label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-border bg-bg px-3 py-2.5 transition-colors duration-200 focus:border-accent"
            />
          </div>
          <div>
            <label htmlFor="password" className="mb-1 block text-sm">رمز عبور</label>
            <div className="flex gap-2">
              <input
                id="password"
                type={show ? 'text' : 'password'}
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-border bg-bg px-3 py-2.5 transition-colors duration-200 focus:border-accent"
              />
              <button type="button" onClick={() => setShow((v) => !v)} className="btn btn-ghost px-3 text-xs">
                {show ? 'مخفی' : 'نمایش'}
              </button>
            </div>
          </div>
          {error && <p className="text-sm text-danger" role="alert">{error}</p>}
          <button type="submit" disabled={loading} className="btn btn-primary w-full py-2.5">
            {loading ? 'در حال ورود...' : 'ورود به حساب کاربری'}
          </button>
        </form>
        <p className="mt-4 text-center text-sm text-text-muted">
          حساب کاربری ندارید؟ <Link to="/register" className="text-accent-light">ثبت‌نام کنید</Link>
        </p>
      </main>
    </div>
  )
}
