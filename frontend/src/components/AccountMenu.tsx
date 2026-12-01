import { useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronDown, CreditCard, LogOut, UserRound, Wallet } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'

export function AccountMenu() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const menuId = useId()

  useEffect(() => {
    if (!open) return
    const onDoc = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  if (!user) return null

  const label = user.full_name?.trim() || user.email

  return (
    <div className="relative" ref={rootRef} data-testid="account-menu">
      <button
        type="button"
        className="account-menu-trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        onClick={() => setOpen((v) => !v)}
      >
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-accent/25 text-accent-light">
          <UserRound size={16} aria-hidden />
        </span>
        <span className="hidden max-w-[9rem] truncate text-sm sm:inline">{label}</span>
        <span className="text-xs text-text-muted sm:hidden">حساب</span>
        <ChevronDown size={14} className={`text-text-muted transition ${open ? 'rotate-180' : ''}`} aria-hidden />
      </button>

      {open && (
        <div
          id={menuId}
          role="menu"
          className="account-menu-panel"
          style={{ direction: 'rtl' }}
        >
          <div className="border-b border-border px-3 py-2">
            <p className="truncate text-sm font-medium">{label}</p>
            <p className="ltr-isolate truncate text-xs text-text-muted">{user.email}</p>
          </div>
          <Link role="menuitem" to="/account" className="account-menu-item" onClick={() => setOpen(false)}>
            <UserRound size={15} aria-hidden /> حساب کاربری
          </Link>
          <Link role="menuitem" to="/wallet" className="account-menu-item" onClick={() => setOpen(false)}>
            <Wallet size={15} aria-hidden /> کیف پول
          </Link>
          <Link role="menuitem" to="/pricing" className="account-menu-item" onClick={() => setOpen(false)}>
            <CreditCard size={15} aria-hidden /> تعرفه‌ها و اشتراک
          </Link>
          <button
            type="button"
            role="menuitem"
            className="account-menu-item text-danger"
            onClick={() => {
              setOpen(false)
              if (window.confirm('از حساب کاربری خارج می‌شوید؟')) void logout()
            }}
          >
            <LogOut size={15} aria-hidden /> خروج
          </button>
        </div>
      )}
    </div>
  )
}
