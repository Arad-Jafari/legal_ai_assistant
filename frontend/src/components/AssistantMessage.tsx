import { useState } from 'react'
import { BaTaxLogo } from './BaTaxLogo'
import type { ChatMessage } from '../types'
import { STATUS_FA } from '../lib/format'
import {
  formatSourceHeadline,
  formatSourcePage,
  splitLegalReferenceSection,
} from '../lib/legalReferences'

export function AssistantMessage({
  message,
  animate = false,
  onOpenSources,
  onRetry,
}: {
  message: ChatMessage
  animate?: boolean
  onOpenSources?: (sourceId?: string) => void
  onRetry?: () => void
}) {
  const [openSource, setOpenSource] = useState<string | null>(null)
  const sources = Array.isArray(message.sources) ? message.sources : []
  const { body } = splitLegalReferenceSection(message.content || '')
  const selected = sources.find((s) => s.source_id === openSource)

  const selectSource = (sourceId: string) => {
    setOpenSource(sourceId)
    onOpenSources?.(sourceId)
  }

  const renderContent = (text: string) => {
    const parts = text.split(/(\[S\d+\])/g)
    return parts.map((part, idx) => {
      const match = part.match(/^\[(S\d+)\]$/)
      if (!match) return <span key={idx}>{part}</span>
      const sid = match[1]
      return (
        <button
          key={idx}
          type="button"
          className="ltr-isolate mx-0.5 rounded bg-accent/20 px-1 text-accent-light transition-colors duration-200 hover:bg-accent/35"
          onClick={() => selectSource(sid)}
          aria-label={`منبع ${sid}`}
        >
          {sid}
        </button>
      )
    })
  }

  return (
    <article
      className={`assistant-message-row flex w-full max-w-3xl gap-3 ${animate ? 'msg-enter' : ''}`}
      data-testid="assistant-message"
      dir="rtl"
    >
      <div className="mt-1 shrink-0">
        <BaTaxLogo size={36} />
      </div>
      <div className="min-w-0 flex-1 rounded-2xl border border-border bg-bg-secondary p-4 shadow-sm shadow-black/10">
        <div className="mb-2 text-xs text-text-muted">
          {message.status_fa || STATUS_FA[message.status] || message.status}
        </div>
        <div className="assistant-answer whitespace-pre-wrap text-right leading-8">{renderContent(body)}</div>
        {onRetry && (
          <button type="button" className="btn btn-ghost mt-3 px-2 py-1 text-xs" onClick={onRetry}>
            تلاش دوباره
          </button>
        )}
        {message.warnings?.length > 0 && (
          <p className="legal-disclaimer mt-3 rounded-xl border border-coin/25 bg-coin-soft px-3 py-2 text-sm text-coin" role="note">
            اعتبار، کامل بودن و آخرین اصلاحات منابع حقوقی باید با مراجع رسمی بررسی شود.
          </p>
        )}
        {sources.length > 0 && (
          <section className="mt-4" data-testid="legal-references" aria-label="مستندات و مواد قانونی">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-medium text-accent-light">مستندات و مواد قانونی</h3>
              {onOpenSources && (
                <button
                  type="button"
                  className="btn btn-ghost px-2 py-1 text-xs"
                  onClick={() => onOpenSources(openSource || undefined)}
                >
                  باز کردن پنل مستندات
                </button>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              {sources.map((s) => (
                <button
                  key={s.source_id}
                  type="button"
                  onClick={() => selectSource(s.source_id)}
                  className="card-interactive px-2.5 py-1.5 text-xs text-text-muted hover:text-text"
                >
                  {formatSourceHeadline(s)}
                </button>
              ))}
            </div>
            {selected && (
              <div className={`mt-3 rounded-xl border border-border bg-surface p-3 text-sm ${animate ? 'msg-enter' : ''}`}>
                <p className="font-medium">{formatSourceHeadline(selected)}</p>
                {formatSourcePage(selected) && (
                  <p className="mt-1 text-text-muted">صفحه منبع: {formatSourcePage(selected)}</p>
                )}
                <p className="mt-1 text-xs text-coin">
                  وضعیت منبع: {selected.requires_review ? 'نیازمند بررسی' : (selected.legal_status || 'نامشخص')}
                </p>
                <p className="mt-1 text-xs text-text-muted">
                  شناسه ارجاع: <span className="ltr-isolate">[{selected.source_id}]</span>
                </p>
                {selected.source_url ? (
                  <a
                    href={selected.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="mt-2 inline-block text-accent-light transition-colors hover:text-text"
                  >
                    مشاهده منبع
                  </a>
                ) : null}
              </div>
            )}
          </section>
        )}
      </div>
    </article>
  )
}
