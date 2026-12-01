import { useEffect, useRef, useState } from 'react'

type Props = {
  active?: boolean
}

/**
 * Pending-state TaxYar assistant illustration.
 * Handcrafted flat SVG + CSS keyframes (no raster art, no animation libraries).
 */
export function ThinkingJudge({ active = true }: Props) {
  const [reducedMotion, setReducedMotion] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const sync = () => setReducedMotion(mq.matches)
    sync()
    mq.addEventListener('change', sync)
    return () => mq.removeEventListener('change', sync)
  }, [])

  useEffect(() => {
    if (!active) return
    const node = rootRef.current
    if (node && typeof node.scrollIntoView === 'function') {
      node.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'nearest' })
    }
  }, [active, reducedMotion])

  if (!active) return null

  return (
    <div
      ref={rootRef}
      className="thinking-judge thinking-judge-visible mx-auto flex w-full max-w-md flex-col items-center gap-3 rounded-3xl border border-[#2d403c] bg-[#15191e]/95 px-5 py-6 text-center shadow-lift sm:max-w-lg sm:gap-3.5 sm:px-6 sm:py-7"
      role="status"
      aria-live="polite"
      aria-busy="true"
      aria-label="دستیار تکس یار در حال بررسی سؤال شماست"
      data-testid="thinking-judge"
    >
      <JudgeSvg staticPose={reducedMotion} />
      <div className="min-w-0 w-full space-y-1.5">
        <p className="text-base font-semibold leading-8 text-[#e8ebef] sm:text-lg">
          در حال بررسی سؤال شما...
        </p>
        <p className="text-sm leading-7 text-[#a6afb9]">
          دستیار تکس یار در حال آماده‌سازی پاسخ شماست.
        </p>
      </div>
      <div
        className={`thinking-dots flex items-center justify-center ${reducedMotion ? 'thinking-dots-static' : ''}`}
        aria-hidden="true"
      >
        <span />
        <span />
        <span />
      </div>
    </div>
  )
}

function JudgeSvg({ staticPose }: { staticPose: boolean }) {
  const headClass = staticPose ? undefined : 'judge-head'
  const blinkClass = staticPose ? undefined : 'judge-blink'
  const writeClass = staticPose ? undefined : 'judge-write-arm'

  return (
    <svg
      viewBox="0 0 320 242"
      xmlns="http://www.w3.org/2000/svg"
      className="thinking-judge-svg h-[9rem] w-[9rem] sm:h-[12rem] sm:w-[12rem] md:h-[14rem] md:w-[14rem]"
      role="img"
      aria-hidden="true"
      data-testid="thinking-judge-svg"
    >
      {/* Background circle */}
      <circle cx="160" cy="112" r="106" fill="#20332e" data-testid="judge-bg-circle" />
      <circle
        cx="160"
        cy="112"
        r="106"
        fill="none"
        stroke="#31836e"
        strokeOpacity="0.35"
        strokeWidth="2"
      />

      {/* Scales of justice (left) */}
      <g data-testid="judge-scales" fill="none" strokeLinecap="round" strokeLinejoin="round">
        <path d="M54 42v72" stroke="#d5aa51" strokeWidth="3" />
        <path d="M38 50h32" stroke="#d5aa51" strokeWidth="3" />
        <path d="M54 42c-6-8-14-10-18-8" stroke="#d5aa51" strokeWidth="2.5" />
        <path d="M54 42c6-8 14-10 18-8" stroke="#d5aa51" strokeWidth="2.5" />
        <path d="M36 50v12" stroke="#83c6b0" strokeWidth="2" />
        <path d="M72 50v12" stroke="#83c6b0" strokeWidth="2" />
        <path d="M28 62h16l-8 12z" fill="#d5aa51" stroke="#d5aa51" strokeWidth="1" />
        <path d="M64 62h16l-8 12z" fill="#d5aa51" stroke="#d5aa51" strokeWidth="1" />
        <circle cx="54" cy="42" r="3.5" fill="#83c6b0" stroke="none" />
      </g>

      {/* Chair */}
      <g data-testid="judge-chair">
        <rect x="116" y="118" width="88" height="52" rx="12" fill="#262b31" />
        <rect x="126" y="126" width="68" height="9" rx="4" fill="#313640" />
      </g>

      {/* Robe / body */}
      <g data-testid="judge-robe">
        <path
          d="M106 140c12-24 30-36 54-36s42 12 54 36v46c-14 12-32 18-54 18s-40-6-54-18v-46z"
          fill="#313640"
        />
        <path d="M146 112h28v20c-4 5-9 7-14 7s-10-2-14-7v-20z" fill="#f4f6f8" />
        <path d="M151 116h18v3.5h-18z" fill="#e2e6ea" />
        <path d="M160 132v40" stroke="#d5aa51" strokeWidth="2.5" strokeLinecap="round" />
      </g>

      {/* Head group: hat, wig, face, glasses, eyes move together */}
      <g className={headClass} data-testid="judge-head">
        <g data-testid="judge-wig" fill="#cbd2d8">
          <ellipse cx="122" cy="86" rx="14" ry="22" />
          <ellipse cx="198" cy="86" rx="14" ry="22" />
          <ellipse cx="116" cy="102" rx="10" ry="12" />
          <ellipse cx="204" cy="102" rx="10" ry="12" />
          <ellipse cx="124" cy="68" rx="9" ry="11" />
          <ellipse cx="196" cy="68" rx="9" ry="11" />
          <path d="M128 52c10-18 54-18 64 0-8-6-20-10-32-10s-24 4-32 10z" />
        </g>

        <ellipse cx="160" cy="82" rx="34" ry="36" fill="#e6b797" data-testid="judge-face" />

        <path
          d="M132 60c8-10 20-14 28-14s20 4 28 14c-10-4-20-6-28-6s-18 2-28 6z"
          fill="#cbd2d8"
        />

        <path d="M140 72c4-3 12-3 16 0" fill="none" stroke="#8f7a68" strokeWidth="2.2" strokeLinecap="round" />
        <path d="M164 72c4-3 12-3 16 0" fill="none" stroke="#8f7a68" strokeWidth="2.2" strokeLinecap="round" />

        <g data-testid="judge-glasses" fill="none" stroke="#2a3038" strokeWidth="2.2">
          <circle cx="146" cy="84" r="9" />
          <circle cx="174" cy="84" r="9" />
          <path d="M155 84h10" strokeLinecap="round" />
          <path d="M137 82h-8" strokeLinecap="round" />
          <path d="M183 82h8" strokeLinecap="round" />
        </g>

        <g className={blinkClass} data-testid="judge-eyes">
          <ellipse cx="146" cy="84" rx="3.2" ry="3.6" fill="#1a1d22" />
          <ellipse cx="174" cy="84" rx="3.2" ry="3.6" fill="#1a1d22" />
          <circle cx="147.2" cy="83" r="0.9" fill="#f5f7fa" />
          <circle cx="175.2" cy="83" r="0.9" fill="#f5f7fa" />
        </g>

        <path
          d="M150 98c4 5 16 5 20 0"
          fill="none"
          stroke="#b8845d"
          strokeWidth="2.2"
          strokeLinecap="round"
        />

        <g data-testid="judge-hat">
          <ellipse cx="160" cy="42" rx="42" ry="10" fill="#1a1e24" />
          <rect x="128" y="22" width="64" height="24" rx="8" fill="#262b31" />
          <rect x="132" y="34" width="56" height="5" rx="2" fill="#d5aa51" />
          <ellipse cx="160" cy="22" rx="28" ry="7" fill="#2f353c" />
        </g>
      </g>

      {/* Wooden desk (stationary) */}
      <g data-testid="judge-desk">
        <path d="M64 176h192c7 0 12 4 12 10v12H52v-12c0-6 5-10 12-10z" fill="#88634a" />
        <path d="M52 198h216v10c0 4-3 7-7 7H59c-4 0-7-3-7-7v-10z" fill="#594333" />
        <rect x="78" y="208" width="11" height="18" rx="2" fill="#4a3729" />
        <rect x="231" y="208" width="11" height="18" rx="2" fill="#4a3729" />
      </g>

      {/* Open legal book on desk */}
      <g data-testid="judge-book">
        <path d="M118 168l42 10 42-10v24l-42 12-42-12v-24z" fill="#3d2f24" />
        <path d="M118 168l42 10v24l-42-12v-22z" fill="#eee7d6" />
        <path d="M160 178l42-10v22l-42 12v-24z" fill="#e6decc" />
        <path d="M160 178v24" stroke="#88634a" strokeWidth="1.6" />
        <path d="M128 180h18M128 186h16" stroke="#c2b79f" strokeWidth="1.5" strokeLinecap="round" />
        <path d="M174 180h18M176 186h16" stroke="#c2b79f" strokeWidth="1.5" strokeLinecap="round" />
      </g>

      {/* Gavel + sound block (right, stationary) */}
      <g data-testid="judge-gavel">
        <rect x="246" y="186" width="38" height="13" rx="3" fill="#6b4c37" />
        <rect x="252" y="182" width="26" height="6" rx="2" fill="#88634a" />
        <rect
          x="260"
          y="154"
          width="11"
          height="30"
          rx="3"
          fill="#6b4c37"
          transform="rotate(30 265.5 169)"
        />
        <rect
          x="248"
          y="148"
          width="30"
          height="15"
          rx="4"
          fill="#88634a"
          transform="rotate(30 263 155.5)"
        />
        <rect
          x="252"
          y="151"
          width="22"
          height="4"
          rx="1"
          fill="#d5aa51"
          transform="rotate(30 263 153)"
          opacity="0.9"
        />
      </g>

      {/* Left resting hand above desk */}
      <g data-testid="judge-left-hand">
        <ellipse cx="108" cy="174" rx="15" ry="9" fill="#e6b797" transform="rotate(-12 108 174)" />
        <path d="M98 172h16" stroke="#d4a57e" strokeWidth="2" strokeLinecap="round" />
      </g>

      {/* Writing arm + pen above book */}
      <g className={writeClass} data-testid="judge-write-arm">
        <path
          d="M210 128c12 10 20 24 22 36"
          fill="none"
          stroke="#313640"
          strokeWidth="14"
          strokeLinecap="round"
        />
        <ellipse cx="232" cy="168" rx="12" ry="8" fill="#e6b797" transform="rotate(24 232 168)" />
        <path
          d="M226 172l16 12"
          stroke="#262b31"
          strokeWidth="3.2"
          strokeLinecap="round"
          data-testid="judge-pen"
        />
        <path d="M240 182l4 3" stroke="#d5aa51" strokeWidth="2.4" strokeLinecap="round" />
      </g>
    </svg>
  )
}
