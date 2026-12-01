import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { BaTaxLogo } from '../components/BaTaxLogo'
import { PublicHeader } from '../components/PublicHeader'
import { MessageComposer } from '../components/MessageComposer'
import { useAuth } from '../hooks/useAuth'
import { savePendingQuestion } from '../services/api'

const SUGGESTIONS = [
  'شرایط اعتبار قرارداد خصوصی چیست؟',
  'چه کسانی مشمول مالیات مستقیم هستند؟',
  'کارفرما چه وظایفی در قبال بیمه کارکنان دارد؟',
  'تاجر چه کسی است؟',
]

export function HomePage() {
  const [question, setQuestion] = useState('')
  const { user } = useAuth()
  const navigate = useNavigate()

  const send = () => {
    const q = question.trim()
    if (!q) return
    savePendingQuestion(q)
    if (!user) {
      navigate('/login')
      return
    }
    navigate('/chat', { state: { pendingQuestion: q } })
  }

  return (
    <div className="min-h-screen">
      <PublicHeader />
      <main className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-3xl flex-col justify-center gap-8 px-4 py-10">
        <div className="page-enter stagger-1 text-center">
          <div className="mx-auto mb-4 inline-flex">
            <BaTaxLogo size={56} />
          </div>
          <p className="mb-2 text-sm font-medium text-accent-light">تکس یار</p>
          <h1 className="text-3xl font-bold leading-tight md:text-4xl">چطور می‌تونم کمکت کنم؟</h1>
          <p className="mt-3 text-base text-text-muted md:text-lg">
            دستیار هوشمند شما در امور حقوقی، مالی و مالیاتی
          </p>
        </div>

        <div className="page-enter stagger-2">
          <MessageComposer value={question} onChange={setQuestion} onSubmit={send} />
        </div>

        <div className="page-enter stagger-3 grid gap-3 sm:grid-cols-2">
          {SUGGESTIONS.map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => setQuestion(item)}
              className="card-interactive px-4 py-3 text-right text-sm text-text-muted hover:text-text"
            >
              {item}
            </button>
          ))}
        </div>

        <p className="page-enter stagger-4 text-center text-xs leading-6 text-text-muted">
          پاسخ‌های تکس یار جنبه اطلاع‌رسانی دارند و جایگزین مشاوره تخصصی حقوقی و مالی نیستند.
        </p>
      </main>
    </div>
  )
}
