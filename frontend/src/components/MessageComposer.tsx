import { useEffect, useRef, useState } from 'react'
import { Send } from 'lucide-react'

type Props = {
  value: string
  onChange: (value: string) => void
  onSubmit: () => void
  disabled?: boolean
  loading?: boolean
  placeholder?: string
  showCost?: boolean
}

export function MessageComposer({
  value,
  onChange,
  onSubmit,
  disabled,
  loading = false,
  placeholder = 'سؤال حقوقی یا مالی خود را بنویسید...',
  showCost = true,
}: Props) {
  const ref = useRef<HTMLTextAreaElement>(null)
  const [composing, setComposing] = useState(false)
  const busy = disabled || loading

  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`
  }, [value])

  const submit = () => {
    if (busy || !value.trim()) return
    onSubmit()
  }

  return (
    <div className={`composer-shell p-3 sm:p-4 ${busy ? 'opacity-90' : ''}`}>
      <label className="sr-only" htmlFor="composer">متن سؤال</label>
      <textarea
        id="composer"
        ref={ref}
        rows={2}
        value={value}
        disabled={busy}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        onCompositionStart={() => setComposing(true)}
        onCompositionEnd={() => setComposing(false)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !composing) {
            e.preventDefault()
            submit()
          }
        }}
        className="w-full resize-none bg-transparent text-[0.95rem] leading-7 text-text placeholder:text-text-muted outline-none disabled:cursor-not-allowed"
      />
      <div className="mt-3 flex items-center justify-between gap-3">
        {showCost ? (
          <p className="text-xs text-coin sm:text-sm">هزینه هر پیام: ۱۰۰ تکس کوین</p>
        ) : (
          <span />
        )}
        <button
          type="button"
          disabled={busy || !value.trim()}
          onClick={submit}
          className="btn btn-primary px-4 py-2 text-sm"
          aria-label="ارسال سؤال"
          aria-busy={loading || undefined}
        >
          <Send size={16} aria-hidden className={loading ? 'animate-pulse' : ''} />
          {loading ? 'در حال ارسال...' : 'ارسال'}
        </button>
      </div>
    </div>
  )
}
