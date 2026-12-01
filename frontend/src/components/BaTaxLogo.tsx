type Props = {
  size?: number
  className?: string
  title?: string
}

/** TaxYar legal brand mark — scales of justice + document motif (component id preserved). */
export function BaTaxLogo({ size = 40, className = '', title = 'تکس یار' }: Props) {
  const id = `batax-logo-${size}`
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      role="img"
      aria-label={title}
      data-testid="batax-logo"
    >
      <defs>
        <linearGradient id={`${id}-bg`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#3a977e" />
          <stop offset="100%" stopColor="#246b5a" />
        </linearGradient>
        <linearGradient id={`${id}-metal`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#f0d58a" />
          <stop offset="100%" stopColor="#d5aa51" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="60" height="60" rx="16" fill={`url(#${id}-bg)`} />
      <rect x="2" y="2" width="60" height="60" rx="16" fill="none" stroke="#84c9b0" strokeOpacity="0.35" />
      {/* Balance beam */}
      <line x1="32" y1="14" x2="32" y2="40" stroke={`url(#${id}-metal)`} strokeWidth="2.4" strokeLinecap="round" />
      <line x1="18" y1="22" x2="46" y2="22" stroke="#e8f5ef" strokeWidth="2.2" strokeLinecap="round" />
      <path d="M18 22c0 6 4 10 7 10s7-4 7-10" fill="none" stroke="#84c9b0" strokeWidth="1.8" />
      <path d="M32 22c0 6 4 10 7 10s7-4 7-10" fill="none" stroke="#84c9b0" strokeWidth="1.8" />
      <circle cx="18" cy="22" r="2.2" fill={`url(#${id}-metal)`} />
      <circle cx="46" cy="22" r="2.2" fill={`url(#${id}-metal)`} />
      {/* Open book base */}
      <path
        d="M16 44c6-4 12-5 16-5s10 1 16 5v8c-6-3-12-4-16-4s-10 1-16 4v-8z"
        fill="#f4f5f7"
        fillOpacity="0.92"
      />
      <path d="M32 39v13" stroke="#31836e" strokeWidth="1.4" />
      <path d="M20 48h8M36 48h8" stroke="#30353d" strokeWidth="1.2" strokeLinecap="round" opacity="0.55" />
    </svg>
  )
}
