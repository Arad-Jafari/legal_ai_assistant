import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { PublicHeader } from '../components/PublicHeader'
import { useAuth } from '../hooks/useAuth'
import type { ApiError } from '../services/api'

export function RegisterPage() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({
    full_name: '', email: '', password: '', password_confirm: '',
  })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (!form.full_name.trim()) return setError('نام و نام خانوادگی الزامی است.')
    if (!form.email.trim()) return setError('لطفاً ایمیل خود را وارد کنید.')
    if (form.password.length < 8) return setError('رمز عبور باید حداقل ۸ نویسه باشد.')
    if (form.password !== form.password_confirm) return setError('تکرار رمز عبور مطابقت ندارد.')
    setLoading(true)
    try {
      await register(form)
      navigate('/chat')
    } catch (err) {
      setError((err as ApiError).message || 'ثبت‌نام انجام نشد.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen">
      <PublicHeader />
      <main className="page-enter mx-auto max-w-md px-4 py-12">
        <h1 className="mb-2 text-2xl font-bold">ساخت حساب کاربری در تکس یار</h1>
        <p className="mb-6 rounded-xl border border-coin/30 bg-coin-soft p-3 text-sm text-coin">
          با ثبت‌نام، ۴۰۰ تکس کوین هدیه دریافت کنید و ۴ سؤال رایگان بپرسید.
        </p>
        <form onSubmit={submit} className="space-y-4 rounded-2xl border border-border bg-surface/90 p-6 shadow-soft">
          {([
            ['full_name', 'نام و نام خانوادگی', 'text'],
            ['email', 'ایمیل', 'email'],
            ['password', 'رمز عبور', 'password'],
            ['password_confirm', 'تکرار رمز عبور', 'password'],
          ] as const).map(([key, label, type]) => (
            <div key={key}>
              <label htmlFor={key} className="mb-1 block text-sm">{label}</label>
              <input
                id={key}
                type={type}
                value={form[key]}
                onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
                className="w-full rounded-xl border border-border bg-bg px-3 py-2.5 transition-colors duration-200 focus:border-accent"
              />
            </div>
          ))}
          {error && <p className="text-sm text-danger" role="alert">{error}</p>}
          <button type="submit" disabled={loading} className="btn btn-primary w-full py-2.5">
            {loading ? 'در حال ثبت‌نام...' : 'ایجاد حساب'}
          </button>
        </form>
        <p className="mt-4 text-center text-sm text-text-muted">
          قبلاً ثبت‌نام کرده‌اید؟ <Link to="/login" className="text-accent-light">ورود</Link>
        </p>
      </main>
    </div>
  )
}
