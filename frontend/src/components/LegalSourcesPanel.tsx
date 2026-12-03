import { useEffect, useRef } from 'react'
import { X } from 'lucide-react'
import type { Source } from '../types'
import { formatSourceHeadline, formatSourcePage } from '../lib/legalReferences'

type Props = {
  open: boolean
  sources: Source[]
  focusedSourceId?: string | null
  onClose: () => void
  onSelectSource?: (sourceId: string) => void
}

export function LegalSourcesPanel({
  open,
  sources,
  focusedSourceId,
  onClose,
  onSelectSource,
}: Props) {
  const onCloseRef = useRef(onClose)

  useEffect(() => {
    onCloseRef.current = onClose
  }, [onClose])

  useEffect(() => {
    if (!open) return
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onCloseRef.current()
      }
    }
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      previousFocus?.focus()
    }
  }, [open])

  if (!open) return null

  const focused = sources.find((s) => s.source_id === focusedSourceId) || sources[0]

  return (
    <>
      <button
        type="button"
        className="sidebar-backdrop fixed inset-0 z-30 lg:hidden"
        aria-label="بستن پنل مستندات"
        onClick={onClose}
      />
      <aside
        className="legal-sources-panel"
        aria-label="مستندات حقوقی"
        data-testid="legal-sources-panel"
        style={{ direction: 'rtl' }}
      >
        <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-3">
          <h2 className="text-sm font-semibold text-accent-light">مستندات حقوقی</h2>
          <button
            type="button"
            className="btn btn-ghost p-1.5"
            aria-label="بستن پنل مستندات"
            onClick={onClose}
          >
            <X size={16} />
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto p-3">
          {sources.length === 0 ? (
            <p className="rounded-xl border border-dashed border-border px-3 py-4 text-sm text-text-muted">
              هنوز منبع معتبری برای این گفتگو انتخاب نشده است.
            </p>
          ) : (
            <ul className="space-y-2">
              {sources.map((s) => (
                <li key={s.source_id}>
                  <button
                    type="button"
                    className={`w-full rounded-xl border px-3 py-2.5 text-right text-sm transition ${
                      focused?.source_id === s.source_id
                        ? 'border-accent/50 bg-accent-soft'
                        : 'border-border bg-bg-elevated/60 hover:bg-surface-hover'
                    }`}
                    onClick={() => onSelectSource?.(s.source_id)}
                  >
                    <span className="block font-medium">{formatSourceHeadline(s)}</span>
                    <span className="ltr-isolate mt-1 block text-xs text-text-muted">[{s.source_id}]</span>
                  </button>
                </li>
              ))}
            </ul>
          )}

          {focused && (
            <div className="mt-4 rounded-xl border border-border bg-surface p-3 text-sm">
              <p className="font-medium">{formatSourceHeadline(focused)}</p>
              {focused.instrument_label ? (
                <p className="mt-1 text-text-muted">{focused.instrument_label}</p>
              ) : null}
              {formatSourcePage(focused) ? (
                <p className="mt-1 text-text-muted">صفحه منبع: {formatSourcePage(focused)}</p>
              ) : null}
              <p className="mt-2 text-xs text-coin">
                وضعیت منبع: {focused.requires_review ? 'نیازمند بررسی' : (focused.legal_status || 'نامشخص')}
              </p>
              {focused.source_url ? (
                <a
                  href={focused.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-2 inline-block text-accent-light hover:text-text"
                >
                  مشاهده منبع
                </a>
              ) : null}
            </div>
          )}
        </div>
      </aside>
    </>
  )
}
