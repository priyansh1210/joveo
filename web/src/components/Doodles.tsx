// Hand-drawn accents, drawn for RoleRadar. Decoration only: hidden from screen readers and from print.

const INK = '#1e1e1e'

/** The logo mark: a radar dial with a sweep and one blip (the same drawing as the favicon). */
export function Mark({ className = '' }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="9" fill="#eba52b" />
      <circle cx="16" cy="16" r="10.5" fill="#fffaf3" stroke={INK} strokeWidth="2.4" />
      <circle cx="16" cy="16" r="5.6" fill="none" stroke={INK} strokeWidth="1.5" strokeDasharray="2.2 1.9" />
      <path d="M16 16V5.5a10.5 10.5 0 0 1 9.09 5.25z" fill={INK} />
      <circle cx="10.8" cy="20.6" r="2.5" fill="#ee6a55" stroke={INK} strokeWidth="1.3" />
      <circle cx="16" cy="16" r="1.7" fill={INK} />
    </svg>
  )
}

/** Two little burst marks, like the lines drawn next to something that just happened. */
export function Rays({ className = '', colour = '#eba52b' }: { className?: string; colour?: string }) {
  return (
    <svg viewBox="0 0 60 44" className={`no-print ${className}`} aria-hidden>
      <path d="M6 40 L14 4 L26 30 Z" fill={colour} />
      <path d="M24 42 L50 14 L56 40 Z" fill={colour} />
    </svg>
  )
}

const starPoints = (cx: number, cy: number, outer: number, inner: number) =>
  Array.from({ length: 16 }, (_, i) => {
    const r = i % 2 ? inner : outer
    const a = (Math.PI * i) / 8 - Math.PI / 2
    return `${cx + r * Math.cos(a)},${cy + r * Math.sin(a)}`
  }).join(' ')

/** An eight-point star. */
export function Star({ className = '', colour = '#a99bff' }: { className?: string; colour?: string }) {
  return (
    <svg viewBox="0 0 100 100" className={`no-print ${className}`} aria-hidden>
      <polygon points={starPoints(50, 50, 48, 21)} fill={colour} />
    </svg>
  )
}

/** A loose loop of marker. */
export function Squiggle({ className = '', colour = '#eba52b' }: { className?: string; colour?: string }) {
  return (
    <svg viewBox="0 0 120 60" className={`no-print ${className}`} aria-hidden>
      <path d="M6 30 C 20 58, 44 58, 52 34 C 58 14, 34 10, 38 32 C 42 54, 80 56, 112 18" fill="none" stroke={colour} strokeWidth="9" strokeLinecap="round" />
    </svg>
  )
}

/** The hero illustration: a big radar, sweep turning slowly, with roles showing up as blips. */
export function RadarDoodle({ className = '' }: { className?: string }) {
  return (
    <svg viewBox="0 0 400 400" className={`no-print ${className}`} aria-hidden>
      <g className="inked">
        <circle cx="200" cy="200" r="170" fill="#fffaf3" stroke={INK} strokeWidth="9" />
        <circle cx="200" cy="200" r="114" fill="none" stroke={INK} strokeWidth="5" strokeDasharray="14 12" />
        <circle cx="200" cy="200" r="58" fill="none" stroke={INK} strokeWidth="5" />
        <path d="M200 30 V370 M30 200 H370" stroke={INK} strokeWidth="3" strokeDasharray="4 10" strokeLinecap="round" />
      </g>
      <g className="origin-center motion-safe:animate-[spin_16s_linear_infinite]" style={{ transformBox: 'view-box' }}>
        <path d="M200 200 L200 30 A170 170 0 0 1 347.2 115 Z" fill={INK} opacity="0.9" />
      </g>
      <g className="inked">
        <circle cx="128" cy="262" r="17" fill="#ee6a55" stroke={INK} strokeWidth="5" />
        <circle cx="282" cy="250" r="12" fill="#eba52b" stroke={INK} strokeWidth="5" />
        <circle cx="166" cy="120" r="9" fill={INK} />
        <circle cx="200" cy="200" r="11" fill={INK} />
      </g>
      <polygon points={starPoints(318, 84, 40, 17)} fill="#a99bff" />
    </svg>
  )
}
