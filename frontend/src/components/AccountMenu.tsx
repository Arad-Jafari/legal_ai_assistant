import { useEffect, useId, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { BookOpen, ChevronDown, CreditCard, LogOut, UserRound, Wallet } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'

type MenuAction = {
  id: string
  label: string
  to?: string
  danger?: boolean
  icon: typeof UserRound
  onSelect?: () => void
}

export function AccountMenu() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const itemRefs = useRef<Array<HTMLAnchorElement | HTMLButtonElement | null>>([])
  const focusFirstItemOnOpen = useRef(false)
  const menuId = useId()

  useEffect(() => {
    if (!open || !focusFirstItemOnOpen.current) return
    focusFirstItemOnOpen.current = false
    itemRefs.current[0]?.focus()
  }, [open])

  useEffect(() => {
    if (!open) return
    const onDoc = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        setOpen(false)
        const trigger = rootRef.current?.querySelector<HTMLButtonElement>('.account-menu-trigger')
        trigger?.focus()
      }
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

  const actions: MenuAction[] = [
    { id: 'account', label: 'حساب کاربری', to: '/account', icon: UserRound },
    { id: 'wallet', label: 'کیف پول', to: '/wallet', icon: Wallet },
    { id: 'resources', label: 'منابع حقوقی من', to: '/resources', icon: BookOpen },
    { id: 'pricing', label: 'تعرفه‌ها و اشتراک', to: '/pricing', icon: CreditCard },
    {
      id: 'logout',
      label: 'خروج',
      danger: true,
      icon: LogOut,
      onSelect: () => {
        setOpen(false)
        if (window.confirm('از حساب کاربری خارج می‌شوید؟')) {
          void logout().then(() => navigate('/login'))
        }
      },
    },
  ]

  const focusItem = (index: number) => {
    const count = actions.length
    if (count === 0) return
    const next = ((index % count) + count) % count
    itemRefs.current[next]?.focus()
  }

  const onMenuKeyDown = (e: React.KeyboardEvent, index: number) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      focusItem(index + 1)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      focusItem(index - 1)
    } else if (e.key === 'Home') {
      e.preventDefault()
      focusItem(0)
    } else if (e.key === 'End') {
      e.preventDefault()
      focusItem(actions.length - 1)
    } else if (e.key === 'Tab') {
      setOpen(false)
    }
  }

  return (
    <div className="relative" ref={rootRef} data-testid="account-menu">
      <button
        type="button"
        className="account-menu-trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        data-testid="account-menu-trigger"
        onClick={() => setOpen((v) => !v)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' || e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            focusFirstItemOnOpen.current = true
            setOpen(true)
          }
        }}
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
          data-testid="account-menu-panel"
        >
          <div className="border-b border-border px-3 py-2">
            <p className="truncate text-sm font-medium">{label}</p>
            <p className="ltr-isolate truncate text-xs text-text-muted">{user.email}</p>
          </div>
          {actions.map((action, index) => {
            const Icon = action.icon
            if (action.to) {
              return (
                <Link
                  key={action.id}
                  role="menuitem"
                  to={action.to}
                  className="account-menu-item"
                  data-testid={`account-menu-${action.id}`}
                  ref={(node) => {
                    itemRefs.current[index] = node
                  }}
                  onClick={() => setOpen(false)}
                  onKeyDown={(e) => onMenuKeyDown(e, index)}
                >
                  <Icon size={15} aria-hidden /> {action.label}
                </Link>
              )
            }
            return (
              <button
                key={action.id}
                type="button"
                role="menuitem"
                className={`account-menu-item ${action.danger ? 'text-danger' : ''}`}
                data-testid={`account-menu-${action.id}`}
                ref={(node) => {
                  itemRefs.current[index] = node
                }}
                onClick={action.onSelect}
                onKeyDown={(e) => onMenuKeyDown(e, index)}
              >
                <Icon size={15} aria-hidden /> {action.label}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
