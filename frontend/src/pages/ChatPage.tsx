import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowDown } from 'lucide-react'
import { AppShell } from '../components/AppShell'
import { AssistantMessage } from '../components/AssistantMessage'
import { BaTaxLogo } from '../components/BaTaxLogo'
import { LegalSourcesPanel } from '../components/LegalSourcesPanel'
import { MessageComposer } from '../components/MessageComposer'
import { ThinkingJudge } from '../components/ThinkingJudge'
import { useAuth } from '../hooks/useAuth'
import { createUuidV4, UuidGenerationError } from '../lib/uuid'
import {
  api,
  clearPendingQuestion,
  loadPendingQuestion,
  type ApiError,
  apiList,
} from '../services/api'
import type { ChatMessage, Source } from '../types'

const SUGGESTIONS = [
  'شرایط اعتبار قرارداد خصوصی چیست؟',
  'چه کسانی مشمول مالیات مستقیم هستند؟',
  'کارفرما چه وظایفی در قبال بیمه کارکنان دارد؟',
  'تاجر چه کسی است؟',
]
const RETRYABLE_STATUSES = new Set([
  'PROVIDER_ERROR', 'RETRIEVAL_ERROR', 'INCOMPLETE_GENERATION', 'UPSTREAM_FAILURE',
])

export function ChatPage() {
  const { conversationId } = useParams()
  const { user, refreshMe } = useAuth()
  const navigate = useNavigate()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [messagesError, setMessagesError] = useState('')
  const [messagesLoading, setMessagesLoading] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [retryQuestion, setRetryQuestion] = useState<{
    question: string
    conversationId: string | null
  } | null>(null)
  const [retryTarget, setRetryTarget] = useState<{
    messageId: string
    question: string
    conversationId: string
  } | null>(null)
  const [animatedIds, setAnimatedIds] = useState<Set<string>>(() => new Set())
  const [judgeLeaving, setJudgeLeaving] = useState(false)
  const [sourcesOpen, setSourcesOpen] = useState(false)
  const [focusedSourceId, setFocusedSourceId] = useState<string | null>(null)
  const [showJumpLatest, setShowJumpLatest] = useState(false)
  const sendLock = useRef(false)
  const submittingRef = useRef(false)
  const retryRequest = useRef<{
    content: string
    idempotencyKey: string
    conversationId: string | null
  } | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const stickToBottom = useRef(true)

  const activeId = conversationId

  useEffect(() => {
    const pending = loadPendingQuestion()
    if (pending) {
      setDraft(pending)
      setNotice('سؤال قبلی شما بازیابی شد. برای ارسال، دکمه ارسال را بزنید.')
    }
  }, [])

  useEffect(() => {
    if (!activeId) {
      if (!submittingRef.current) {
        setMessages([])
        setMessagesError('')
        setMessagesLoading(false)
        setAnimatedIds(new Set())
        setSourcesOpen(false)
        setFocusedSourceId(null)
      }
      return
    }
    if (submittingRef.current) return

    let cancelled = false
    setMessagesLoading(true)
    setMessagesError('')
    setAnimatedIds(new Set())
    void apiList<ChatMessage>(`/api/v1/conversations/${activeId}/messages/`, {
      label: 'پیام‌های گفتگو',
    })
      .then(({ items }) => {
        if (!cancelled) setMessages(items)
      })
      .catch((err: ApiError) => {
        if (!cancelled) {
          setMessages([])
          setMessagesError(err.message || 'بارگذاری پیام‌ها ناموفق بود.')
        }
      })
      .finally(() => {
        if (!cancelled) setMessagesLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [activeId])

  const scrollToBottom = useCallback((behavior: ScrollBehavior = 'smooth') => {
    const node = bottomRef.current
    if (node && typeof node.scrollIntoView === 'function') {
      node.scrollIntoView({ behavior, block: 'end' })
    }
  }, [])

  useEffect(() => {
    if (!stickToBottom.current) {
      setShowJumpLatest(true)
      return
    }
    scrollToBottom(submitting ? 'smooth' : 'smooth')
    setShowJumpLatest(false)
  }, [messages, submitting, judgeLeaving, scrollToBottom])

  const onScrollArea = () => {
    const el = scrollRef.current
    if (!el) return
    const distance = el.scrollHeight - el.scrollTop - el.clientHeight
    const nearBottom = distance < 96
    stickToBottom.current = nearBottom
    setShowJumpLatest(!nearBottom)
  }

  const balance = user?.wallet?.available_balance ?? 0
  const insufficient = balance < 100

  const panelSources: Source[] = useMemo(() => {
    const map = new Map<string, Source>()
    for (const m of messages) {
      if (m.role !== 'assistant' || !Array.isArray(m.sources)) continue
      for (const s of m.sources) map.set(s.source_id, s)
    }
    return Array.from(map.values())
  }, [messages])

  const ensureConversation = async () => {
    if (activeId) return activeId
    const created = await api<{ id: string; title: string; created_at: string; updated_at: string }>(
      '/api/v1/conversations/',
      { method: 'POST', json: {} },
    )
    window.dispatchEvent(new Event('batax:conversations-changed'))
    navigate(`/chat/${created.id}`, { replace: true })
    return created.id
  }

  const markAnimated = (ids: string[]) => {
    setAnimatedIds((prev) => {
      const next = new Set(prev)
      ids.forEach((id) => next.add(id))
      return next
    })
  }

  const send = async (text?: string) => {
    const content = (text ?? draft).trim()
    if (!content || submitting || sendLock.current) return
    if (insufficient) {
      setError('موجودی تکس کوین شما کافی نیست.')
      return
    }

    let clientMessageId: string
    let idempotencyKey: string
    try {
      // Generate both IDs before mutating UI so a UUID failure keeps the draft.
      clientMessageId = createUuidV4()
      const previousAttempt = retryRequest.current
      idempotencyKey = previousAttempt
        && previousAttempt.content === content
        && previousAttempt.conversationId === (activeId || null)
          ? previousAttempt.idempotencyKey
          : createUuidV4()
    } catch (err) {
      const message =
        err instanceof UuidGenerationError
          ? err.message
          : 'امکان ایجاد شناسه امن درخواست در این مرورگر وجود ندارد. از اتصال امن (HTTPS) استفاده کنید یا مرورگر را به‌روزرسانی کنید.'
      setError(message)
      return
    }

    retryRequest.current = { content, idempotencyKey, conversationId: activeId || null }
    setRetryQuestion(null)
    setRetryTarget(null)
    setError('')
    setSubmitting(true)
    submittingRef.current = true
    setJudgeLeaving(false)
    sendLock.current = true
    stickToBottom.current = true

    const userMsg: ChatMessage = {
      id: clientMessageId,
      role: 'user',
      content,
      status: 'SUBMITTED',
      charged_coins: 0,
      warnings: [],
      limitations: [],
      created_at: new Date().toISOString(),
    }
    markAnimated([userMsg.id])
    setMessages((prev) => [...prev, userMsg])
    setDraft('')
    clearPendingQuestion()
    setNotice('')

    try {
      const cid = await ensureConversation()
      if (retryRequest.current?.idempotencyKey === idempotencyKey) {
        retryRequest.current.conversationId = cid
      }
      const result = await api<{
        message: ChatMessage | null
        charged_coins: number
        wallet: { available_balance: number }
        status?: string
      }>(`/api/v1/conversations/${cid}/messages/`, {
        method: 'POST',
        // Single key for this attempt — sendLock prevents duplicate posts/charges.
        json: { content, idempotency_key: idempotencyKey },
      })

      retryRequest.current = null
      if (result.message && RETRYABLE_STATUSES.has(result.message.status)) {
        setRetryTarget({ messageId: result.message.id, question: content, conversationId: cid })
      }
      setJudgeLeaving(true)
      await new Promise((r) => window.setTimeout(r, 160))
      if (result.message) {
        markAnimated([result.message.id])
        setMessages((prev) => [...prev, result.message as ChatMessage])
      }
      await refreshMe()
      window.dispatchEvent(new Event('batax:conversations-changed'))
    } catch (err) {
      const apiErr = err as ApiError
      setError(apiErr.message || 'ارسال پیام با خطا مواجه شد.')
      setRetryQuestion({
        question: content,
        conversationId: retryRequest.current?.conversationId ?? activeId ?? null,
      })
      // Preserve composer input and drop the optimistic bubble so retry is clean.
      setDraft(content)
      setMessages((prev) => prev.filter((m) => m.id !== userMsg.id))
    } finally {
      submittingRef.current = false
      setSubmitting(false)
      setJudgeLeaving(false)
      sendLock.current = false
    }
  }

  const showJudge = submitting && !judgeLeaving
  const showWelcome = !messagesLoading && messages.length === 0 && !submitting && !messagesError
  const conversationTitle = activeId ? 'گفتگو' : 'گفتگوی جدید'

  const openSources = (sourceId?: string) => {
    if (sourceId) setFocusedSourceId(sourceId)
    setSourcesOpen(true)
  }

  return (
    <AppShell
      title={conversationTitle}
      flushContent
      showSourcesToggle={panelSources.length > 0}
      sourcesOpen={sourcesOpen}
      onToggleSources={() => setSourcesOpen((v) => !v)}
      rightPanel={
        <LegalSourcesPanel
          open={sourcesOpen}
          sources={panelSources}
          focusedSourceId={focusedSourceId}
          onClose={() => setSourcesOpen(false)}
          onSelectSource={setFocusedSourceId}
        />
      }
    >
      <div className="chat-workspace flex h-full min-h-0 flex-col" data-testid="chat-workspace" dir="rtl">
        <div
          ref={scrollRef}
          className="chat-scroll relative min-h-0 flex-1 overflow-y-auto px-4 py-5"
          onScroll={onScrollArea}
          data-testid="chat-scroll"
        >
          <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col gap-4">
            {notice && (
              <p className="msg-enter rounded-xl border border-accent/25 bg-accent-soft px-3 py-2 text-sm text-accent-light" role="status">
                {notice}
              </p>
            )}
            {messagesError && <p className="msg-enter text-sm text-danger" role="alert">{messagesError}</p>}
            {messagesLoading && <p className="text-sm text-text-muted">در حال بارگذاری پیام‌ها...</p>}

            {showWelcome && (
              <div className="page-enter flex flex-1 flex-col items-center justify-center px-2 py-8 text-center" data-testid="chat-welcome">
                <BaTaxLogo size={72} className="mb-4 shadow-soft" />
                <p className="mb-2 text-sm font-medium text-accent-light">تکس یار</p>
                <h2 className="text-2xl font-bold md:text-3xl">چطور می‌تونم کمکت کنم؟</h2>
                <p className="mt-3 max-w-md text-sm leading-7 text-text-muted md:text-base">
                  دستیار هوشمند شما در امور حقوقی، مالی و مالیاتی
                </p>
                <div className="mt-8 grid w-full gap-3 sm:grid-cols-2">
                  {SUGGESTIONS.map((item) => (
                    <button
                      key={item}
                      type="button"
                      onClick={() => setDraft(item)}
                      className="card-interactive px-4 py-3 text-right text-sm text-text-muted hover:text-text"
                    >
                      {item}
                    </button>
                  ))}
                </div>
                <p className="mt-8 text-xs leading-6 text-text-muted">
                  پاسخ‌های تکس یار جنبه اطلاع‌رسانی دارند و جایگزین مشاوره تخصصی حقوقی و مالی نیستند.
                </p>
              </div>
            )}

            {messages.map((m) => (
              m.role === 'user' ? (
                <div
                  key={m.id}
                  className={`user-message ml-auto max-w-[min(92%,36rem)] rounded-2xl bg-accent/25 px-4 py-3 text-right leading-8 shadow-sm shadow-black/10 ${
                    animatedIds.has(m.id) ? 'msg-enter' : ''
                  }`}
                  data-testid="user-message"
                  dir="rtl"
                >
                  {m.content}
                </div>
              ) : (
                <AssistantMessage
                  key={m.id}
                  message={m}
                  animate={animatedIds.has(m.id)}
                  onOpenSources={openSources}
                  onRetry={!submitting && retryTarget?.messageId === m.id
                    && retryTarget.conversationId === (activeId || null)
                    ? () => { void send(retryTarget.question) }
                    : undefined}
                />
              )
            ))}

            {showJudge && <ThinkingJudge active />}
            {judgeLeaving && (
              <div className="fade-out">
                <ThinkingJudge active />
              </div>
            )}

            {error && (
              <div className="msg-enter rounded-xl border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger" role="alert">
                <p>{error}</p>
                {retryQuestion && !submitting && retryQuestion.conversationId === (activeId || null) && (
                  <button type="button" className="btn btn-ghost mt-2 px-2 py-1 text-xs" onClick={() => void send(retryQuestion.question)}>
                    تلاش دوباره
                  </button>
                )}
              </div>
            )}
            {insufficient && (
              <div className="msg-enter rounded-xl border border-danger/40 bg-danger-soft p-3 text-sm">
                موجودی تکس کوین شما کافی نیست. برای ادامه گفتگو، پلن حرفه‌ای تکس یار را فعال کنید.
                <div className="mt-2 flex gap-3">
                  <Link to="/pricing" className="text-accent-light">مشاهده تعرفه‌ها</Link>
                  <Link to="/checkout/pro" className="text-coin">ارتقا به پلن حرفه‌ای</Link>
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {showJumpLatest && (
            <button
              type="button"
              className="jump-latest-btn"
              onClick={() => {
                stickToBottom.current = true
                scrollToBottom()
                setShowJumpLatest(false)
              }}
            >
              <ArrowDown size={16} aria-hidden />
              رفتن به آخرین پیام
            </button>
          )}
        </div>

        <div className="chat-composer-dock shrink-0 border-t border-border/80 bg-bg/95 px-4 py-3 backdrop-blur safe-area-bottom">
          <div className="mx-auto max-w-3xl">
            <MessageComposer
              value={draft}
              onChange={(value) => {
                setDraft(value)
                if (retryQuestion && value.trim() !== retryQuestion.question) setRetryQuestion(null)
              }}
              onSubmit={() => void send()}
              disabled={submitting || insufficient}
              loading={submitting}
            />
          </div>
        </div>
      </div>
    </AppShell>
  )
}
