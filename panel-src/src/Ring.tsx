// The ring from the logo. It shows a score, large at the top of a tab and small for each part.
import { useId } from "react"

export type Level = "bad" | "change" | "good"
export const levelOfPercent = (pct: number): Level => (pct >= 75 ? "good" : pct >= 50 ? "change" : "bad")

const SIZE = { large: 13, small: 12 } // how thick the ring is

/** A ring that is filled up to a percentage. The large one has a yellow end. */
export function Ring({ percent, level, size, className }: { percent: number; level: Level; size: keyof typeof SIZE; className?: string }) {
  const id = useId()
  return (
    <svg aria-hidden viewBox="0 0 100 100" fill="none" strokeWidth={SIZE[size]} className={className}>
      {level === "good" && (
        <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
          <stop stopColor="var(--good-start)" /><stop offset="1" stopColor="var(--good-end)" />
        </linearGradient>
      )}
      <circle cx="50" cy="50" r="43" className="stroke-track" />
      <circle cx="50" cy="50" r="43" pathLength="100" transform="rotate(-90 50 50)" stroke={level === "good" ? `url(#${id})` : `var(--${level}-bar)`}
        strokeDasharray={`${percent} ${100 - percent}`} className="transition-all duration-700 motion-reduce:transition-none" />
      {size === "large" && (
        <g className="origin-center transition-transform duration-700 motion-reduce:transition-none" style={{ transform: `rotate(${percent * 3.6}deg)` }}>
          <circle cx="50" cy="7" r="6.5" strokeWidth="0" className="fill-sun" />
        </g>
      )}
    </svg>
  )
}

export function Logo() {
  return (
    <span className="flex items-center gap-2 text-xl whitespace-nowrap">
      <svg aria-hidden viewBox="0 0 26 26" className="size-6 shrink-0 text-good" fill="none" stroke="currentColor" strokeWidth="5">
        <circle cx="13" cy="13" r="10" strokeOpacity=".3" /><path d="M13 3a10 10 0 1 1-9.5 6.9" strokeLinecap="round" />
      </svg>
      CV Scorer
    </span>
  )
}

/** The last line of every screen. */
export function Footer() {
  return <p className="bg-deep px-4 py-4 text-sm text-white">Our own estimate, not an employer's ATS score.</p>
}
