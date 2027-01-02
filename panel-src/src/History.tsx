// The scores so far: a small chart at the top of the panel, and a tab with a larger one and a table.
import { useState, type KeyboardEvent, type PointerEvent } from "react"
import { Button } from "@/components/ui/button"
import { levelOfPercent } from "@/Ring"
import { change, changes, points, type Check } from "@/trend"

export type Saved = { path: string; checks: Check[] }

const card = "sheet p-5 text-sm"
const FEW = 20 // more checks than this are behind a button
const MOST_POINTS = 30 // in a chart

const dayOf = (at: string) => new Date(at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })
const timeOf = (at: string) => new Date(at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })

/** The last score and the score now, for the corner of the panel. */
export function ScoreTrend({ saved, isCrowded, onOpen }: { saved: Saved | null; isCrowded: boolean; onOpen: () => void }) {
  const now = saved?.checks.at(-1)
  if (!saved || !now) return null
  const scores = changes(saved.checks, now).slice(-MOST_POINTS).map((check) => check.cv_score)
  const before = scores.at(-2)
  return (
    <button type="button" onClick={onOpen} title="Show the score history"
      aria-label={before === undefined ? `Score now ${now.cv_score}. Show the score history` : `Last score ${before}, now ${now.cv_score}, ${change(now.cv_score, before)}. Show the score history`}
      className={`cursor-pointer items-center gap-2 rounded-md px-1.5 py-1 hover:bg-accent ${isCrowded ? "hidden min-[350px]:flex" : "flex"}`}>
      {scores.length > 1 && <Line scores={scores} width={44} height={24} className={`h-6 w-11 hidden ${isCrowded ? "min-[400px]:block" : "min-[340px]:block"}`} />}
      <span className="text-right text-xs leading-tight whitespace-nowrap">
        {before !== undefined && <span className="block text-muted-foreground">Last {before}</span>}
        <b className="block">Now {now.cv_score}</b>
      </span>
    </button>
  )
}

function Line({ scores, width, height, className }: { scores: number[]; width: number; height: number; className: string }) {
  const at = points(scores, width, height, 4)
  const [x, y] = at.at(-1)!
  return (
    <svg aria-hidden viewBox={`0 0 ${width} ${height}`} className={className}>
      <polyline points={at.join(" ")} fill="none" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="stroke-good" />
      <circle cx={x} cy={y} r="3" className="fill-good" />
    </svg>
  )
}

export function History({ saved, error }: { saved: Saved | null; error: string }) {
  const [all, setAll] = useState(false)
  const now = saved?.checks.at(-1)
  const problem = error && <p role="status" className={`text-destructive ${card}`}>{error}</p>
  if (!saved || !now) return problem || <p className={`text-muted-foreground ${card}`}>Your first score will appear here in a few seconds.</p>
  const newest = [...saved.checks].reverse()
  const shown = all ? newest : newest.slice(0, FEW)
  return (
    <>
      {problem}
      <Chart checks={changes(saved.checks, now)} />
      <section className={card}>
        <h2 className="headline text-2xl">All checks</h2>
        <table className="mt-2 w-full text-left">
          <thead className="text-xs text-muted-foreground">
            <tr className="border-b">
              <th scope="col" className="py-1.5 pr-2 font-medium">When</th>
              <th scope="col" className="py-1.5 pr-2 font-medium">Checked for</th>
              <th scope="col" className="py-1.5 pr-2 text-right font-medium">CV</th>
              <th scope="col" className="py-1.5 text-right font-medium">Job</th>
            </tr>
          </thead>
          <tbody className="divide-y align-top">
            {shown.map((check, i) => (
              <tr key={`${check.at} ${i}`}>
                <td className="py-2 pr-2 text-xs whitespace-nowrap">{dayOf(check.at)}<span className="block text-muted-foreground">{timeOf(check.at)}</span></td>
                <td className="w-full py-2 pr-2 break-words">
                  <span className="font-medium">{check.profile}</span>
                  <span className="block text-xs text-muted-foreground">{check.country || "No country"}</span>
                  {check.job && <span className="block text-xs text-muted-foreground">Job: {check.job}</span>}
                  {check.cv && <span className="block text-xs break-all text-muted-foreground">{check.cv}</span>}
                </td>
                <td className="py-2 pr-2 text-right font-semibold tabular-nums">{check.cv_score}</td>
                <td className="py-2 text-right font-semibold tabular-nums">{check.job_score ?? "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {shown.length < newest.length && <Button variant="outline" className="mt-3 w-full" onClick={() => setAll(true)}>Show all {newest.length} checks</Button>}
      </section>
      <p className="px-1 text-xs break-words text-muted-foreground">
        This list is kept only on this computer, in <span className="break-all">{saved.path}</span>. You can open it in Excel, or delete it. It holds scores and names, not the text of your CV.
      </p>
    </>
  )
}

const WIDTH = 300
const HEIGHT = 96

/** The CV score over time. Point at it, or use the arrow keys, to read one check. */
function Chart({ checks }: { checks: Check[] }) {
  const [chosen, setChosen] = useState<number | null>(null)
  const drawn = checks.slice(-MOST_POINTS)
  const scores = drawn.map((check) => check.cv_score)
  const now = drawn.at(-1)!
  const before = drawn.at(-2)
  const at = points(scores, WIDTH, HEIGHT, 8)
  const low = Math.min(...scores)
  const high = Math.max(...scores)
  const picked = chosen === null ? null : Math.min(chosen, drawn.length - 1)
  const point = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const x = ((event.clientX - box.left) / box.width) * WIDTH
    setChosen(at.reduce((best, [place], i) => (Math.abs(place - x) < Math.abs(at[best][0] - x) ? i : best), 0))
  }
  const press = (event: KeyboardEvent) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
    if (!step) return
    event.preventDefault()
    setChosen(Math.max(0, Math.min(drawn.length - 1, (picked ?? drawn.length - 1) + step)))
  }
  return (
    <section className={card}>
      <h2 className="headline text-2xl">CV score for {now.profile}{now.country && `, ${now.country}`}</h2>
      <div className="mt-4 flex items-end gap-6">
        <p><span className="mb-2 block text-xs text-muted-foreground">Now</span><b className={`text-6xl leading-[0.85] font-extrabold tracking-tighter tabular-nums ${{ bad: "text-bad", change: "text-change", good: "text-good" }[levelOfPercent(now.cv_score)]}`}>{now.cv_score}</b></p>
        {before && <p><span className="block text-xs text-muted-foreground">Last</span><b className="text-2xl leading-none tabular-nums">{before.cv_score}</b></p>}
        {before && <p className="ml-auto text-muted-foreground">{change(now.cv_score, before.cv_score).replace(/^./, (c) => c.toUpperCase())}</p>}
      </div>
      {before ? (
        <>
          <div className="mt-3 flex gap-2">
            <div aria-hidden className="flex flex-col justify-between py-0.5 text-right text-xs text-muted-foreground tabular-nums">
              <span>{high}</span>{low !== high && <span>{low}</span>}
            </div>
            <svg
              viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="min-w-0 flex-1 touch-pan-y rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-primary"
              tabIndex={0} role="img" aria-label={`Line chart of ${drawn.length} scores, from ${scores[0]} to ${now.cv_score}. The table below has every score.`}
              onPointerMove={point} onPointerDown={point} onPointerLeave={() => setChosen(null)} onKeyDown={press} onBlur={() => setChosen(null)}
            >
              {picked !== null && <line x1={at[picked][0]} x2={at[picked][0]} y1="0" y2={HEIGHT} className="stroke-border" />}
              <polyline points={at.join(" ")} fill="none" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="stroke-good" />
              {at.map(([x, y], i) => (i === (picked ?? at.length - 1) ? <circle key={i} cx={x} cy={y} r="4.5" strokeWidth="2" className="fill-good stroke-card" /> : null))}
            </svg>
          </div>
          <p role="status" className="mt-1 text-xs text-muted-foreground">
            {picked === null ? `${drawn.length} scores since ${dayOf(drawn[0].at)}` : `${dayOf(drawn[picked].at)}, ${timeOf(drawn[picked].at)}: ${scores[picked]}`}
          </p>
        </>
      ) : <p className="mt-2 text-muted-foreground">The chart starts when the score for this role and country changes.</p>}
    </section>
  )
}
