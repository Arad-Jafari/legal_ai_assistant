import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Coins } from 'lucide-react'
import { formatNumberFa } from '../lib/format'

type Props = {
  balance: number
  remainingMessages?: number
  planName?: string | null
  compact?: boolean
  className?: string
  /** When true, wraps the indicator in a wallet link. */
  linkToWallet?: boolean
}

export function CoinBalance({
  balance,
  remainingMessages,
  planName,
  compact = false,
  className = '',
  linkToWallet = false,
}: Props) {
  const prev = useRef(balance)
  const [pulse, setPulse] = useState(false)

  useEffect(() => {
    if (prev.current !== balance) {
      setPulse(true)
      prev.current = balance
      const t = window.setTimeout(() => setPulse(false), 750)
      return () => window.clearTimeout(t)
    }
  }, [balance])

  const body = (
    <div
      className={`coin-chip inline-flex items-center gap-2 ${compact ? 'coin-chip-compact' : ''} ${pulse ? 'coin-pulse' : ''} ${className}`}
      data-testid="coin-balance"
    >
      <span className="coin-chip-icon" aria-hidden>
        <Coins size={compact ? 15 : 18} />
      </span>
      <span className="min-w-0 text-start">
        <span className="block font-medium text-coin leading-tight">
          {formatNumberFa(balance)} تکس کوین
        </span>
        {!compact && remainingMessages != null && (
          <span className="mt-0.5 block text-[0.7rem] leading-tight text-coin/80 sm:text-xs">
            {formatNumberFa(remainingMessages)} پیام باقی‌مانده
            {planName ? ` · ${planName}` : ''}
          </span>
        )}
      </span>
    </div>
  )

  if (linkToWallet) {
    return (
      <Link
        to="/wallet"
        className="rounded-xl focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-coin"
        aria-label="مشاهده کیف پول و موجودی تکس کوین"
      >
        {body}
      </Link>
    )
  }

  return body
}
