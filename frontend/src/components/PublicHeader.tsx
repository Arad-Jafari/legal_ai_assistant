import { Link } from 'react-router-dom'
import { BaTaxLogo } from './BaTaxLogo'
import { useAuth } from '../hooks/useAuth'

/** Public / auth-page header. Physical: brand left, login/register top-right. */
export function PublicHeader() {
  const { user } = useAuth()
  return (
    <header className="public-header sticky top-0 z-20 border-b border-border/80 bg-bg-secondary/75 backdrop-blur-md">
      <div
        className="public-header-inner mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3"
        style={{ direction: 'ltr' }}
      >
        <Link
          to={user ? '/chat' : '/'}
          className="flex items-center gap-2 transition-colors duration-200"
          aria-label="تکس یار"
        >
          <BaTaxLogo size={34} />
          <span className="text-xl font-bold tracking-tight text-accent-light hover:text-text" dir="rtl">تکس یار</span>
        </Link>
        <nav className="flex flex-wrap items-center justify-end gap-2 text-sm text-text-muted sm:gap-3" dir="rtl">
          <Link to="/pricing" className="btn btn-ghost px-2 py-1.5">تعرفه‌ها</Link>
          {user ? (
            <>
              <Link to="/chat" className="btn btn-ghost px-2 py-1.5">گفتگوها</Link>
              <Link to="/account" className="btn btn-primary px-3 py-1.5 text-text">حساب کاربری</Link>
            </>
          ) : (
            <>
              <Link to="/login" className="btn btn-ghost px-2 py-1.5">ورود</Link>
              <Link to="/register" className="btn btn-primary px-3 py-1.5 text-text">
                ثبت‌نام
              </Link>
            </>
          )}
        </nav>
      </div>
    </header>
  )
}
