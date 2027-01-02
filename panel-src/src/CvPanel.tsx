// CV Scorer panel: React + Tailwind + shadcn/ui. One panel for Chrome and Word.
// Needs only three shadcn components: npx shadcn@latest add button tabs textarea
// Flow: 1. My CV (automatic: best role, what is right and wrong)  2. Job match (paste a job)  3. Bullets (all of them)
import { useEffect, useId, useRef, useState, type ReactNode } from "react"
import { Button } from "@/components/ui/button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { average } from "@/changes"
import { FilePicker } from "@/FilePicker"
import { findLink } from "@/link"
import { Footer, levelOfPercent, Logo, Ring, type Level } from "@/Ring"

export type Finding = {
  level: Level
  title: string
  reason?: string
  points: number // minus = lost, plus = earned
  items: string[] // exactly what is missing or wrong
  bullets: number[] // the bullets with this problem, from 0
  where: string // the same in words, such as "Bullets 2 and 5"
  problem: string // a short name for the problem, which stays the same when the CV changes
}
export type Problem = Pick<Finding, "bullets" | "where" | "problem"> // something wrong in some bullets
export type Opening = { verb: string; text: string; score: number } // the whole bullet with another first verb
export type Part = { name: string; score: number; max: number; details: Finding[] } // details add up to the score
export type Score = { parts: Part[]; findings: Finding[] } // parts add up to the total; findings is the short summary
export type Choice = { id: string; name: string; field: string }
export type Role = Choice & { fit: number; title: string } // fit in percent, and the job title in the CV that counts as this role
export type Keyword = { use: string; now: string } // the job says "use", the CV says "now", and both mean the same
export type Match = { jobTitle: string; score: Score; missing: { skill: string; required: boolean }[]; keywords: Keyword[] }
export type Bullet = { id: string; number: number; text: string; score: number; reasons?: string; suggestion?: Suggestion }
export type Suggestion = { text: string; score: number; why: string[]; missing: string } // why it is better, and what it still lacks
export type Job = { url: string } | { text: string }

type Props = {
  fileName: string
  roles: Role[] // the roles that fit well, best first, or only the closest one if none does
  role: Role // the one that the general score is based on
  field: string // such as "Hospitality"
  allRoles: Choice[] // every role the tool knows
  cvScore: Score
  match: Match | null // null until a job is added
  jobText: string // the description that "match" is about
  jobsRead: number // goes up when a job is read from the page beside the panel, which opens its tab
  bullets: Bullet[]
  host: "word" | "chrome"
  onRole: (id: string) => void
  onMatch: (job: Job) => Promise<void> // fills "match"; throw an Error with a clear message if a link cannot be read
  onImprove: (b: Bullet) => Promise<string> // fills b.suggestion, or returns why there is none; the only language model call
  onOpenings: (bullets: Bullet[]) => Promise<Record<number, Opening[]>> // other first verbs, by bullet number; no language model
  onReplace: (b: Bullet, text: string) => Promise<void> // Word only
  onFile: (file: File) => Promise<string> // the text of a job description file
  actions?: ReactNode // buttons at the top
  notice?: ReactNode // what is starting, missing or wrong
  checks?: Problem[] // the full CV check, which can also name bullets
  country?: ReactNode // which country the CV is for, and its rules
  jobCountry?: ReactNode // where the job seems to be
  cvExtra?: (onJump: (p: Problem) => void) => ReactNode // below the CV score
  jobExtra?: ReactNode // below the job match
  history?: ReactNode // the scores so far
  trend?: (onOpen: () => void) => ReactNode // the last score and the one now, at the top
}

// Red = wrong, yellow = needs a change, green = good. Always paired with a number or a word.
const look: Record<Level, { box: string; text: string }> = {
  bad: { box: "bg-bad-soft text-bad", text: "text-bad" },
  change: { box: "bg-sun text-ink", text: "text-change" },
  good: { box: "bg-good-soft text-good", text: "text-good" },
}
const barColour: Record<Level, string> = { bad: "var(--bad-bar)", change: "var(--change-bar)", good: "var(--good)" }
const card = "sheet"
// For these, another first verb is enough, so the panel offers a choice of verbs.
const OPENING_PROBLEMS = ["Start with the same word as other bullets", "No strong first verb"]
const levelOf = (score: number): Level => (score >= 8 ? "good" : score >= 5 ? "change" : "bad")
const sum = (list: Finding[]) => list.reduce((n, f) => n + f.points, 0)
const signed = (n: number) => (n < 0 ? `−${-n}` : `+${n}`)
const why = (e: unknown, other: string) => (e instanceof Error && e.message ? e.message : other)

export function CvPanel(props: Props) {
  const { jobsRead } = props
  const [tab, setTab] = useState(jobsRead ? "job" : "cv")
  const [problem, setProblem] = useState("") // show only the bullets with this problem
  const heading = useRef<HTMLHeadingElement>(null)
  const weak = props.bullets.filter((b) => b.score < 8)
  const style = "h-12 flex-none rounded-none border-0 border-b-4 border-transparent px-0 pt-2 text-sm font-semibold min-[360px]:text-[15px] text-ink/75 hover:text-ink data-[state=active]:border-ink data-[state=active]:bg-transparent data-[state=active]:text-ink group-data-[variant=default]/tabs-list:data-[state=active]:shadow-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ink focus-visible:outline-none dark:text-ink/75 dark:hover:text-ink dark:data-[state=active]:border-ink dark:data-[state=active]:bg-transparent dark:data-[state=active]:text-ink"
  // Every tab stays in the page, so that nothing typed is lost by looking at another one.
  const content = "mt-0 space-y-4 px-4 pt-5 pb-8 data-[state=inactive]:hidden"
  const open = (name: string, only = "") => {
    setTab(name)
    setProblem(only)
    window.scrollTo(0, 0)
  }
  useEffect(() => {
    if (jobsRead) open("job")
  }, [jobsRead])
  // Look it up again after each score, so that a bullet leaves the list when it is fixed.
  const only = !problem ? undefined
    : [...[props.cvScore, props.match?.score].flatMap((s) => s?.parts ?? []).flatMap((p) => p.details), ...(props.checks ?? [])]
      .find((f) => f.problem === problem && f.bullets.length > 0)
  const verbs = useOpenings(props, only && OPENING_PROBLEMS.includes(only.problem) ? only.bullets : [])
  const jump = (f: Problem) => {
    open("bullets", f.problem)
    // The message that had the keyboard focus is on the other tab.
    requestAnimationFrame(() => heading.current?.focus({ preventScroll: true }))
  }
  return (
    <Tabs value={tab} onValueChange={(name) => { setTab(name); setProblem("") }} className="min-h-full gap-0 bg-background text-foreground">
      <header className="flex items-center justify-between gap-3 px-4 py-3">
        <div className="min-w-0">
          <h1 className="headline"><Logo /></h1>
          <p role="status" className="mt-1 truncate text-xs text-muted-foreground">{props.fileName}</p>
        </div>
        <div className="flex shrink-0 items-center gap-2">{props.trend?.(() => open("history"))}{props.actions}</div>
      </header>
      <TabsList className="flex w-full justify-start group-data-[orientation=horizontal]/tabs:h-auto gap-3 rounded-none bg-sun px-4 py-0 min-[360px]:gap-5">
        <TabsTrigger value="cv" className={style}>My CV</TabsTrigger>
        <TabsTrigger value="job" className={style}>Job match</TabsTrigger>
        <TabsTrigger value="bullets" className={style}>
          Bullets{weak.length > 0 && <span className="rounded-full bg-deep px-2 text-xs text-white">{weak.length}</span>}
        </TabsTrigger>
        {props.history && <TabsTrigger value="history" className={style}>History</TabsTrigger>}
      </TabsList>
      {props.notice}
      <TabsContent value="cv" forceMount className={content}>
        <Total score={props.cvScore} title="Your CV score" subtitle={`Scored for ${props.role.name}`} />
        {props.country}
        <RoleCard {...props} />
        <ScoreView score={props.cvScore} bullets={props.bullets} onJump={jump} />
        <Button variant="main" className="h-12 w-full text-base" onClick={() => open("job")}>
          {props.match ? "See my job match" : "Match with a job"}
        </Button>
        {props.cvExtra?.(jump)}
      </TabsContent>
      <TabsContent value="job" forceMount className={content}>
        <JobBox {...props} />
        {props.match && props.jobCountry}
        {props.match && <JobResult {...props} match={props.match} weak={weak} onJump={jump} />}
        {props.match && props.jobExtra}
      </TabsContent>
      <TabsContent value="bullets" forceMount className={content}>
        <div className={"flex items-center justify-between gap-3 px-1"}>
          <h2 ref={heading} tabIndex={-1} className="headline text-2xl outline-none">
            {only ? only.where : `${props.bullets.length} bullet${props.bullets.length === 1 ? "" : "s"}`}
            {props.bullets.length > 0 && <span className="mt-1 block text-sm font-normal tracking-normal text-muted-foreground">{only ? only.problem : `Average ${average(props.bullets)} out of 10`}</span>}
          </h2>
          {only ? <Button variant="outline" size="sm" onClick={() => open("bullets")}>Show all bullets</Button>
            : <p className="shrink-0 text-sm text-muted-foreground">{weak.length ? `${weak.length} can be improved` : props.bullets.length ? "All strong" : "No bullet points about your work were found."}</p>}
        </div>
        {verbs.found && <p className="px-1 text-sm text-muted-foreground">Choose another first verb below, but only one that says what you really did.</p>}
        {verbs.error && <p role="status" className={`p-5 text-sm ${card} ${look.bad.text}`}>{verbs.error}</p>}
        {/* The other cards are only hidden, so that nothing typed in them is lost. */}
        {props.bullets.map((b) => (
          <div key={b.id + b.text} hidden={only && !only.bullets.includes(b.number - 1)}><BulletCard {...props} bullet={b} openings={verbs.found?.[b.number]} /></div>
        ))}
      </TabsContent>
      <TabsContent value="history" forceMount className={content}>{props.history}</TabsContent>
      <Footer />
    </Tabs>
  )
}

/** Other first verbs for these bullets, asked for again when a bullet changes. */
function useOpenings({ bullets, onOpenings }: Props, places: number[]) {
  const [state, setState] = useState<{ found?: Record<number, Opening[]>; error?: string }>({})
  const wanted = places.length ? JSON.stringify([places, bullets.map((b) => b.text)]) : ""
  useEffect(() => {
    let isOld = false
    setState({})
    if (wanted) {
      onOpenings(bullets.filter((b) => places.includes(b.number - 1))).then(
        (found) => isOld || setState({ found }),
        (e) => isOld || setState({ error: why(e, "Other verbs could not be loaded.") }),
      )
    }
    return () => { isOld = true }
  }, [wanted])
  return state
}

const STRONG_FIT = 70 // percent, the same as in server/score.py

function RoleCard({ roles, role, field, allRoles, onRole }: Props) {
  const [best] = roles
  const strong = best.fit >= STRONG_FIT
  const rows = roles.some((r) => r.id === role.id) ? roles : [...roles, role]
  const fields = [...new Set(allRoles.map((r) => r.field))].sort()
  return (
    <section className={`p-5 ${card}`}>
      <p className="text-sm text-muted-foreground">{strong ? "Your CV fits best as" : "The closest role is"}</p>
      <h2 className="headline mt-1 mb-1 text-2xl">{best.name}</h2>
      {field && <p className="text-sm text-muted-foreground">Field: {field}</p>}
      {!strong && <p className={`mt-2 rounded-md px-3 py-2 text-sm ${look.change.box}`}>Your CV is not a strong fit for any role yet. A strong fit is {STRONG_FIT}% or more.</p>}
      <div className="mt-3 space-y-1">
        {rows.map((r) => (
          <button key={r.id} type="button" aria-pressed={r.id === role.id} onClick={() => onRole(r.id)}
            className={`-mx-2 block w-[calc(100%+1rem)] cursor-pointer rounded-md px-2 py-2 text-left text-sm hover:bg-muted ${r.id === role.id ? "bg-muted font-semibold" : ""}`}>
            <span className="flex justify-between gap-3"><span>{r.name}</span><span className="tabular-nums">{r.fit}%</span></span>
            <span className="mt-1.5 block h-2 bg-track">
              <span className="block h-2" style={{ width: `${r.fit}%`, background: barColour[levelOfPercent(r.fit)] }} />
            </span>
            {r.title && r.title.toLowerCase() !== r.name.toLowerCase() && (
              <span className="mt-1.5 block text-xs font-normal text-muted-foreground">Your job title “{r.title}” counts as this role.</span>
            )}
          </button>
        ))}
      </div>
      <label className="mt-3 block text-xs text-muted-foreground">
        Score your CV for another role
        <select value="" onChange={(e) => onRole(e.target.value)}
          className="mt-1 h-11 w-full cursor-pointer rounded-md border border-input bg-card px-2 text-sm text-foreground outline-none focus-visible:ring-2 focus-visible:ring-primary">
          <option value="" disabled>Choose from {allRoles.length} roles</option>
          {fields.map((name) => (
            <optgroup key={name} label={name}>
              {allRoles.filter((r) => r.field === name).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </optgroup>
          ))}
        </select>
      </label>
    </section>
  )
}

const totalOf = (score: Score) => score.parts.reduce((n, p) => n + p.score, 0)

/** The score in its ring, the first thing to see. */
function Total({ score, title, subtitle }: { score: Score; title: string; subtitle: string }) {
  const total = totalOf(score)
  return (
    <section className="pb-2">
      <h2 className="headline text-[2rem]">{title}</h2>
      <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>
      <div className="mt-4 flex items-center gap-5">
        <div className="relative size-44 shrink-0 min-[350px]:size-52" role="img" aria-label={`Score ${total} out of 100`}>
          <Ring percent={total} level={levelOfPercent(total)} size="large" />
          <p className="absolute inset-0 flex flex-col items-center justify-center">
            <b className={`text-7xl leading-[0.85] font-extrabold tracking-tighter tabular-nums ${look[levelOfPercent(total)].text}`}>{total}</b>
            <span className="mt-2 text-sm font-semibold">out of 100</span>
          </p>
        </div>
        <p className="min-w-0 space-y-4 text-sm font-semibold">
          <span className="block"><b className={`block text-3xl leading-none font-extrabold tracking-tight tabular-nums ${look.good.text}`}>+{total}</b> earned</span>
          <span className="block"><b className={`block text-3xl leading-none font-extrabold tracking-tight tabular-nums ${look.bad.text}`}>−{100 - total}</b> lost</span>
        </p>
      </div>
    </section>
  )
}

// Four or five clickable sub-scores, then either the open one or "children" (the summary by default).
type Jump = { onJump: (p: Problem) => void } // show the bullets with a problem

function ScoreView({ score: { parts, findings }, bullets, onJump, children }: Jump & { score: Score; bullets: Bullet[]; children?: ReactNode }) {
  const [open, setOpen] = useState<number | null>(null)
  return (
    <div className="space-y-4">
      <div className={`grid auto-cols-fr grid-flow-col gap-0.5 p-2 ${card}`}>
        {parts.map((p, i) => (
          <button key={p.name} type="button" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)}
            className={`flex min-w-0 cursor-pointer flex-col items-center rounded-md px-0.5 py-2 hover:bg-muted ${open === i ? "bg-muted ring-2 ring-good" : ""}`}>
            <span className="relative block size-11 min-[350px]:size-13">
              <Ring percent={(p.score / p.max) * 100} level={levelOfPercent((p.score / p.max) * 100)} size="small" />
              <b className="absolute inset-0 grid place-items-center text-base font-extrabold tabular-nums">{p.score}</b>
            </span>
            <span className="mt-2 block text-[10px] font-semibold tracking-tight min-[350px]:text-[11px] whitespace-nowrap">{p.name}</span>
            <span className="block text-[11px] text-muted-foreground">out of {p.max}</span>
          </button>
        ))}
      </div>

      {open !== null ? (
        <>
          <div className="flex items-center justify-between px-1">
            <h2 className="headline text-2xl">{parts[open].name}</h2>
            <Button variant="outline" size="sm" onClick={() => setOpen(null)}>Back</Button>
          </div>
          {parts[open].name === "Writing" && bullets.length > 0 && (
            <p className="px-1 text-sm text-muted-foreground">
              This is the average of your {bullets.length} bullets: {average(bullets)} out of 10.{bullets.length >= 10 && " With this many, one better bullet moves it only a little."}
            </p>
          )}
          <LostAndEarned list={parts[open].details} onJump={onJump} />
        </>
      ) : children ?? (
        <>
          <LostAndEarned list={findings} onJump={onJump} />
          <p className="px-1 text-xs text-muted-foreground">These are the biggest points. Select a score above to see all of its points.</p>
        </>
      )}
    </div>
  )
}

function LostAndEarned({ list, onJump }: Jump & { list: Finding[] }) {
  return (
    <>
      <Findings title="What is wrong" list={list.filter((f) => f.points < 0)} onJump={onJump} />
      <Findings title="What is right" list={list.filter((f) => f.points > 0)} onJump={onJump} />
    </>
  )
}

function Findings({ title, list, onJump }: Jump & { title: string; list: Finding[] }) {
  if (!list.length) return null
  const total = sum(list)
  return (
    <section>
      <h3 className="headline mb-3 flex justify-between px-1 pt-2 text-2xl">
        {title}<span className={look[total < 0 ? "bad" : "good"].text}>{signed(total)}</span>
      </h3>
      <ul className={`divide-y px-5 ${card}`}>
        {list.map((f) => (
          <li key={f.title} className={`relative -mx-5 flex gap-3 px-5 py-3.5 text-sm ${f.bullets.length ? "hover:bg-muted" : ""}`}>
            <b className={`w-8 shrink-0 text-lg leading-5 font-extrabold tabular-nums ${look[f.level].text}`}>{signed(f.points)}</b>
            <div className="min-w-0 flex-1 space-y-1">
              <b className="block font-semibold">{f.title}</b>
              <Items list={f.items} />
              {f.reason && <span className="block text-muted-foreground">{f.reason}</span>}
              {f.bullets.length > 0 && <GoToBullets problem={f} onJump={onJump} label={f.points < 0 ? "Improve" : "Show"} />}
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Which bullets, and a button that opens them. It covers its whole row, so that a click anywhere works. */
export function GoToBullets({ problem, label = "Improve", onJump }: Jump & { problem: Problem; label?: string }) {
  return (
    <span className="flex items-center justify-between gap-3 pt-1">
      <span className="font-medium">{problem.where}</span>
      <Button size="sm" variant={label === "Improve" ? "default" : "outline"} aria-label={`${label}: ${problem.problem}, ${problem.where}`} onClick={() => onJump(problem)}
        className="cursor-pointer after:absolute after:inset-0 focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-primary">
        {label}
      </Button>
    </span>
  )
}

const FEW = 8 // more items than this are behind a button

export function Items({ list }: { list: string[] }) {
  const [all, setAll] = useState(false)
  if (!list.length) return null
  const shown = all || list.length <= FEW + 1 ? list : list.slice(0, FEW)
  return (
    <ul className="flex flex-wrap gap-1 py-0.5">
      {shown.map((item) => <li key={item} className="max-w-full rounded-sm bg-accent px-1.5 py-0.5 text-xs leading-relaxed break-words">{item}</li>)}
      {shown.length < list.length && (
        <li><button type="button" onClick={() => setAll(true)} className="relative z-10 cursor-pointer rounded-md px-1.5 py-0.5 text-xs leading-relaxed font-medium underline underline-offset-4 outline-none focus-visible:ring-2 focus-visible:ring-primary">Show {list.length - shown.length} more</button></li>
      )}
    </ul>
  )
}

function JobBox({ match, jobText, onMatch, onFile }: Props) {
  const [open, setOpen] = useState(!match)
  const [value, setValue] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  useEffect(() => {
    if (jobText) setOpen(false)
  }, [jobText])
  const link = findLink(value)
  const isLink = link !== undefined
  const run = async () => {
    setBusy(true)
    setError("")
    try {
      await onMatch(link ? { url: link } : { text: value.trim() })
      setOpen(false)
    } catch (e) {
      setError(why(e, "Could not match. Check that the local server is running."))
    }
    setBusy(false)
  }
  if (match && !open) {
    return (
      <div className={`flex items-center gap-3 py-3 pl-5 pr-3 text-sm ${card}`}>
        <span className="min-w-0 flex-1 truncate"><span className="text-muted-foreground">Job: </span><b>{match.jobTitle}</b></span>
        <Button variant="outline" size="sm" onClick={() => { setValue(jobText); setOpen(true) }}>Change job</Button>
      </div>
    )
  }
  return (
    <section className={`space-y-3 p-5 ${card}`}>
      <label htmlFor="job" className="headline block text-2xl">Paste a job link or the full description</label>
      <Textarea id="job" spellCheck={false} autoComplete="off" placeholder={"https://…\n\nor the whole job description"} rows={7} value={value} onChange={(e) => setValue(e.target.value)} className="max-h-72 min-h-36 text-base md:text-sm" />
      <FilePicker label="Or choose a file" onError={setError} onFile={async (file) => { setValue(await onFile(file)); setError("") }} />
      <Button variant="main" className="h-12 w-full text-base" onClick={run} disabled={!value.trim() || busy}>
        {busy ? (isLink ? "Reading the job page…" : "Matching…") : "Match with my CV"}
      </Button>
      <p role="status" className={`text-sm ${error ? look.bad.text : "text-muted-foreground"}`}>
        {error || (isLink ? "This opens the page on the internet. Your CV is not sent. If the site blocks it, paste the description instead." : "Your score and what to change will appear here.")}
      </p>
    </section>
  )
}

function JobResult({ match, weak, onJump, ...props }: Props & Jump & { match: Match; weak: Bullet[] }) {
  const [show, setShow] = useState(0)
  const { missing, keywords } = match
  const steps = [["Missing", missing.length], ["Keywords", keywords.length], ["Bullets", weak.length]] as const
  const total = totalOf(match.score)
  return (
    <>
    <Total score={match.score} title={total >= 75 ? "Good match" : total >= 50 ? "Getting there" : "Needs work"} subtitle={`For ${match.jobTitle}`} />
    <ScoreView score={match.score} bullets={props.bullets} onJump={onJump}>
      <h3 className="headline px-1 pt-2 text-2xl">What to change for this job</h3>
      <div className="grid grid-cols-3 gap-2">
        {steps.map(([name, count], i) => (
          <Button key={name} variant={show === i ? "default" : "outline"} aria-pressed={show === i} className="h-11 px-1" onClick={() => setShow(i)}>
            {name} ({count})
          </Button>
        ))}
      </div>
      {steps[show][1] === 0 && <p className={`p-5 text-sm ${card}`}>Nothing to change here.</p>}
      {show === 0 && missing.length > 0 && (
        <Rows note="The job asks for these. Add one only if you really have it.">
          {missing.map((m) => (
            <li key={m.skill} className="flex items-center justify-between gap-3 py-3">
              <b>{m.skill}</b>
              <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold ${look[m.required ? "bad" : "change"].box}`}>{m.required ? "Required" : "Nice to have"}</span>
            </li>
          ))}
        </Rows>
      )}
      {show === 1 && keywords.length > 0 && (
        <Rows note="You already have these. Use the job's own words for them.">
          {keywords.map((k) => (
            <li key={k.use} className="py-3">
              <span className="block text-muted-foreground">Your CV says “{k.now}”</span>
              <b className={look.good.text}>Use “{k.use}”</b>
            </li>
          ))}
        </Rows>
      )}
      {show === 2 && weak.map((b) => <BulletCard key={b.id + b.text} {...props} bullet={b} />)}
    </ScoreView>
    </>
  )
}

function Rows({ note, children }: { note: string; children: ReactNode }) {
  return (
    <section className={`px-5 pb-1 pt-4 text-sm ${card}`}>
      <p className="text-muted-foreground">{note}</p>
      <ul className="divide-y">{children}</ul>
    </section>
  )
}

function BulletCard({ bullet, host, openings, onImprove, onReplace }: Pick<Props, "host" | "onImprove" | "onReplace"> & { bullet: Bullet; openings?: Opening[] }) {
  const [chosen, setChosen] = useState<Opening | null>(null) // another first verb
  const next: Suggestion | undefined = chosen
    ? { ...chosen, why: [`Starts with “${chosen.verb}” instead of “${bullet.text.split(" ")[0]}”`], missing: "" }
    : bullet.suggestion
  const id = useId()
  const [fills, setFills] = useState<Record<number, string>>({})
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState("")
  const [failed, setFailed] = useState("") // why there is no better line
  const strong = bullet.score >= 8
  const pieces = next?.text.split(/(\[[^\]]+\])/) ?? [] // odd pieces are [placeholders] the user must fill
  const waiting = pieces.some((_, i) => i % 2 === 1 && !fills[i]?.trim())
  const text = pieces.map((p, i) => (i % 2 && filled(p, fills[i])) || p).join("")

  const improve = async () => {
    setBusy(true)
    setNote("")
    setFailed("")
    try {
      setFailed(await onImprove(bullet))
    } catch (e) {
      setFailed(why(e, "Rewriting is unavailable. Check that Ollama is running."))
    }
    setBusy(false)
  }
  const choose = (opening: Opening) => {
    setChosen(opening.verb === chosen?.verb ? null : opening)
    setFills({})
    setNote("")
  }
  const copy = () =>
    navigator.clipboard.writeText(text).then(() => setNote("Copied."), () => setNote("Copy was blocked. Select the text and press Ctrl+C."))
  const replace = () => onReplace(bullet, text).catch((e) => setNote(why(e, "This line has changed in Word. Score again first.")))

  return (
    <article className={`p-5 text-sm ${card}`}>
      <h3 className="mb-2 flex justify-between gap-3 text-xs font-semibold text-muted-foreground">
        Bullet {bullet.number}{strong && !next && <b className={look.good.text}>Strong</b>}
      </h3>
      <Line score={bullet.score}>
        <span className={`text-[15px] ${next ? "text-muted-foreground" : ""}`}>{bullet.text}</span>
        {bullet.reasons && !next && <span className="mt-1 block text-xs text-muted-foreground">{bullet.reasons}</span>}
      </Line>
      {next && (
        <div className="mt-4 border-t pt-4">
          <Line score={next.score}>
            <span className="text-base font-semibold">
              {pieces.map((p, i) => i % 2 === 0 ? p : (
                <input key={i} id={`${id}-${i}`} autoComplete="off" aria-label={p.slice(1, -1)} placeholder={p.slice(1, -1)} value={fills[i] ?? ""}
                  onChange={(e) => setFills({ ...fills, [i]: e.target.value })}
                  style={{ width: `${Math.max(p.length + 1, (fills[i] ?? "").length + 2)}ch` }}
                  className="max-w-full rounded-sm bg-sun px-1.5 py-0.5 text-ink placeholder:text-ink/70" />
              ))}
            </span>
            <span className="mt-1.5 block text-xs text-muted-foreground"><b>Why it’s better:</b> {next.why.join(". ")}.</span>
            {next.score < 8 && next.missing && <span className="mt-1 block text-xs text-muted-foreground">{next.missing}</span>}
          </Line>
        </div>
      )}
      {(next || !strong) && (
        <div className="mt-3 flex gap-2">
          {!next ? <Button onClick={improve} disabled={busy}>{busy ? "Writing…" : "Improve"}</Button>
            : <>
                {host === "word" && <Button onClick={replace} disabled={waiting}>Replace</Button>}
                <Button variant="outline" onClick={copy}>Copy</Button>
              </>}
        </div>
      )}
      {openings && openings.length > 0 && (
        <div role="group" aria-label="Start with another verb" className="mt-3 flex flex-wrap items-center gap-1.5">
          <span className="w-full text-xs text-muted-foreground">Start with:</span>
          {openings.map((o) => (
            <Button key={o.verb} size="xs" variant={o.verb === chosen?.verb ? "default" : "outline"} aria-pressed={o.verb === chosen?.verb} onClick={() => choose(o)}>{o.verb}</Button>
          ))}
        </div>
      )}
      {openings?.length === 0 && (
        <p className="mt-3 text-xs text-muted-foreground">{strong ? "No other verb in our list fits this bullet." : "No other verb in our list fits this bullet. Select Improve for a new line."}</p>
      )}
      <p role="status" className={`mt-3 rounded-md px-3 py-2 empty:hidden ${look.change.box}`}>{failed}</p>
      <p role="status" className="mt-3 text-muted-foreground empty:hidden">{note || (busy ? "This can take a minute or more." : next && waiting ? "Fill in the yellow part with your own real detail." : "")}</p>
    </article>
  )
}

/** What the user typed in a gap. "35" in the gap [X%] means 35%. */
function filled(gap: string, typed = "") {
  const text = typed.trim()
  return gap.endsWith("%]") && /^[\d.,]+$/.test(text) ? `${text}%` : text
}

function Line({ score, children }: { score: number; children: ReactNode }) {
  return (
    <div className="flex items-start gap-4">
      <p className="min-w-0 flex-1 leading-relaxed">{children}</p>
      <b className={`shrink-0 text-base font-extrabold tabular-nums ${look[levelOf(score)].text}`}>{score}/10</b>
    </div>
  )
}
