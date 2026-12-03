import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { BookOpen, Menu, MessageSquareText, PanelLeftClose, PanelLeftOpen, Plus, Trash2, X } from 'lucide-react'
import { AccountMenu } from './AccountMenu'
import { BaTaxLogo } from './BaTaxLogo'
import { CoinBalance } from './CoinBalance'
import { useAuth } from '../hooks/useAuth'
import { api, apiList, type ApiError } from '../services/api'
import type { Conversation } from '../types'

const SIDEBAR_KEY = 'batax.ui.sidebarCollapsed'

type Props = {
  children: React.ReactNode
  /** Optional right-side panel (e.g. legal sources). */
  rightPanel?: React.ReactNode
  title?: string
  showSourcesToggle?: boolean
  sourcesOpen?: boolean
  onToggleSources?: () => void
  /** When true, outer content pane does not scroll (chat manages its own pane). */
  flushContent?: boolean
}

export function AppShell({
  children,
  rightPanel,
  title,
  showSourcesToggle = false,
  sourcesOpen = false,
  onToggleSources,
  flushContent = false,
}: Props) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [listError, setListError] = useState('')
  const [conversationsLoading, setConversationsLoading] = useState(true)
  const [mobileOpen, setMobileOpen] = useState(false)
  const mobileMenuTriggerRef = useRef<HTMLButtonElement>(null)
  const mobileNewChatRef = useRef<HTMLButtonElement>(null)
  const mobileSidebarRef = useRef<HTMLElement>(null)
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(SIDEBAR_KEY) === '1'
    } catch {
      return false
    }
  })

  const activeId = location.pathname.startsWith('/chat/')
    ? location.pathname.slice('/chat/'.length).split('/')[0]
    : undefined

  const closeMobileSidebar = useCallback(() => {
    if (mobileOpen) mobileMenuTriggerRef.current?.focus()
    setMobileOpen(false)
  }, [mobileOpen])

  const loadConversations = useCallback(async () => {
    setConversationsLoading(true)
    setListError('')
    try {
      const { items } = await apiList<Conversation>('/api/v1/conversations/', {
        label: 'فهرست گفتگوها',
      })
      setConversations(items)
    } catch (err) {
      setConversations([])
      setListError((err as ApiError).message || 'بارگذاری گفتگوها ناموفق بود.')
    } finally {
      setConversationsLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadConversations()
  }, [loadConversations, location.pathname])

  useEffect(() => {
    const onRefresh = () => {
      void loadConversations()
    }
    window.addEventListener('batax:conversations-changed', onRefresh)
    return () => window.removeEventListener('batax:conversations-changed', onRefresh)
  }, [loadConversations])

  useEffect(() => {
    try {
      localStorage.setItem(SIDEBAR_KEY, collapsed ? '1' : '0')
    } catch {
      /* ignore */
    }
  }, [collapsed])

  useEffect(() => {
    if (!mobileOpen) return
    mobileNewChatRef.current?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        closeMobileSidebar()
        return
      }
      if (e.key !== 'Tab') return

      const focusable = Array.from(
        mobileSidebarRef.current?.querySelectorAll<HTMLElement>(
          'a[href], button:not(:disabled)',
        ) || [],
      ).filter((element) => element.getClientRects().length > 0)
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (!first || !last) return

      if (e.shiftKey && (document.activeElement === first || !mobileSidebarRef.current?.contains(document.activeElement))) {
        e.preventDefault()
        last.focus()
      } else if (!e.shiftKey && (document.activeElement === last || !mobileSidebarRef.current?.contains(document.activeElement))) {
        e.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [closeMobileSidebar, mobileOpen])

  const removeConversation = async (id: string) => {
    if (!window.confirm('آیا از حذف این گفتگو مطمئن هستید؟')) return
    await api(`/api/v1/conversations/${id}/`, { method: 'DELETE' })
    setConversations((prev) => prev.filter((c) => c.id !== id))
    if (activeId === id) navigate('/chat')
  }

  const balance = user?.wallet?.available_balance ?? 0
  const remaining = user?.wallet?.remaining_messages ?? 0
  const desktopCollapsed = collapsed

  return (
    <div className="app-shell" data-testid="app-shell">
      {mobileOpen && (
        <button
          type="button"
          className="sidebar-backdrop fixed inset-0 z-40 md:hidden"
          aria-label="بستن فهرست گفتگوها"
          onClick={closeMobileSidebar}
        />
      )}

      <aside
        className={`app-sidebar ${mobileOpen ? 'app-sidebar-mobile-open' : ''} ${desktopCollapsed ? 'app-sidebar-collapsed' : ''}`}
        id="conversation-sidebar"
        ref={mobileSidebarRef}
        role={mobileOpen ? 'dialog' : undefined}
        aria-modal={mobileOpen ? true : undefined}
        aria-label="فهرست گفتگوها"
        data-testid="conversation-sidebar"
        style={{ direction: 'rtl' }}
      >
        <div className="flex items-center justify-between gap-2 px-3 pt-4 pb-2">
          <Link
            to="/chat"
            className="flex min-w-0 items-center gap-2"
            onClick={closeMobileSidebar}
            aria-label="تکس یار — صفحه گفتگو"
          >
            <BaTaxLogo size={36} />
            {!desktopCollapsed && (
              <span className="truncate text-base font-bold text-accent-light">تکس یار</span>
            )}
          </Link>
          <button
            type="button"
            className="btn btn-ghost app-mobile-only p-1.5"
            aria-label="بستن"
            onClick={closeMobileSidebar}
          >
            <X size={18} />
          </button>
        </div>

        <div className="px-3 pb-3">
          <button
            type="button"
            ref={mobileNewChatRef}
            onClick={() => {
              navigate('/chat')
              closeMobileSidebar()
            }}
            className={`btn btn-primary w-full ${desktopCollapsed ? 'px-2 py-2.5' : 'px-3 py-2.5 text-sm'}`}
            aria-label="گفتگوی جدید"
            title="گفتگوی جدید"
          >
            <Plus size={16} />
            {!desktopCollapsed && <span>گفتگوی جدید</span>}
          </button>
        </div>

        <Link to="/resources" className="btn btn-ghost mx-3 mb-3 justify-start gap-2 px-2 py-2 text-sm" aria-label="منابع حقوقی من" aria-current={location.pathname === '/resources' ? 'page' : undefined} title="منابع حقوقی من" onClick={closeMobileSidebar}>
          <BookOpen size={18} aria-hidden />{!desktopCollapsed && <span>منابع حقوقی من</span>}
        </Link>
        {!desktopCollapsed && (
          <p className="px-4 pb-2 text-xs font-medium text-text-muted">گفتگوهای اخیر</p>
        )}

        <div className="min-h-0 flex-1 space-y-1 overflow-y-auto px-2 pb-3">
          {conversationsLoading && !desktopCollapsed && (
            <p className="px-2 text-sm text-text-muted">در حال بارگذاری گفتگوها...</p>
          )}
          {listError && !desktopCollapsed && (
            <div className="mx-1 space-y-2 rounded-xl border border-danger/30 bg-danger-soft p-3 text-sm text-danger" role="alert">
              <p>{listError}</p>
              <button type="button" className="btn btn-outline px-3 py-1 text-xs" onClick={() => void loadConversations()}>
                تلاش مجدد
              </button>
            </div>
          )}
          {!conversationsLoading && !listError && conversations.length === 0 && !desktopCollapsed && (
            <p className="mx-1 rounded-xl border border-dashed border-border px-3 py-4 text-sm text-text-muted">
              هنوز گفتگویی ثبت نشده است.
            </p>
          )}
          {conversations.map((c) => (
            <div
              key={c.id}
              className={`conv-item flex items-center gap-1 rounded-xl border border-transparent px-1.5 py-1.5 ${
                c.id === activeId ? 'conv-item-active' : ''
              }`}
            >
              <button
                type="button"
                className={`flex min-w-0 flex-1 items-center gap-2 text-sm ${desktopCollapsed ? 'justify-center' : 'text-right'}`}
                title={c.title}
                onClick={() => {
                  navigate(`/chat/${c.id}`)
                  closeMobileSidebar()
                }}
              >
                <MessageSquareText size={14} className="shrink-0 text-text-muted" aria-hidden />
                {!desktopCollapsed && <span className="truncate">{c.title}</span>}
              </button>
              {!desktopCollapsed && (
                <button
                  type="button"
                  aria-label="حذف گفتگو"
                  className="btn btn-ghost p-1.5"
                  onClick={() => void removeConversation(c.id)}
                >
                  <Trash2 size={14} className="text-text-muted" />
                </button>
              )}
            </div>
          ))}
        </div>

        <div className="mt-auto border-t border-border p-3">
          <button
            type="button"
            className="btn btn-ghost app-desktop-only w-full justify-start gap-2 px-2 py-2 text-sm"
            onClick={() => setCollapsed((v) => !v)}
            aria-pressed={desktopCollapsed}
            aria-label={desktopCollapsed ? 'باز کردن نوار گفتگوها' : 'جمع کردن نوار گفتگوها'}
            data-testid="sidebar-collapse-toggle"
          >
            {desktopCollapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
            {!desktopCollapsed && <span>جمع کردن نوار</span>}
          </button>
          {!desktopCollapsed && (
            <Link
              to="/privacy"
              className="btn btn-ghost mt-1 w-full justify-start px-2 py-2 text-sm"
              onClick={closeMobileSidebar}
            >
              حریم خصوصی
            </Link>
          )}
        </div>
      </aside>

      <div className="app-main-column">
        <header className="app-header" data-testid="app-header">
          <div className="app-header-left">
            <button
              type="button"
              className="btn btn-ghost app-mobile-only p-2"
              aria-label="منوی گفتگوها"
              aria-expanded={mobileOpen}
              aria-controls="conversation-sidebar"
              ref={mobileMenuTriggerRef}
              onClick={() => setMobileOpen(true)}
            >
              <Menu size={20} />
            </button>
            <div className="app-balance-full"><CoinBalance
              balance={balance}
              remainingMessages={remaining}
              planName={user?.plan?.name_fa}
              linkToWallet
            /></div>
            <div className="app-balance-compact"><CoinBalance balance={balance} compact linkToWallet /></div>
            {title ? (
              <h1 className="hidden max-w-[14rem] truncate text-sm font-medium text-text-muted lg:block xl:max-w-xs">
                {title}
              </h1>
            ) : null}
          </div>

          <div className="app-header-right">
            {showSourcesToggle && (
              <button
                type="button"
                className={`btn btn-outline app-sources-toggle px-2.5 py-1.5 text-xs sm:text-sm ${sourcesOpen ? 'border-accent bg-accent-soft' : ''}`}
                onClick={onToggleSources}
                aria-pressed={sourcesOpen}
                aria-label="باز کردن پنل مستندات حقوقی"
                data-testid="sources-panel-toggle"
              >
                <BookOpen size={16} aria-hidden />
                <span className="app-sources-toggle-label">مستندات حقوقی</span>
              </button>
            )}
            <Link to="/pricing" className="btn btn-ghost app-desktop-only px-2 py-1.5 text-sm">
              تعرفه‌ها
            </Link>
            <AccountMenu />
          </div>
        </header>

        <div className="app-content-row">
          <div
            className={`app-content-scroll ${flushContent ? 'app-content-scroll-flush' : ''}`}
            data-testid="app-content-scroll"
          >
            {children}
          </div>
          {rightPanel}
        </div>
      </div>
    </div>
  )
}
