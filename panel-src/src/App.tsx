import { useEffect, useMemo, useRef, useState } from "react"
import { Button } from "@/components/ui/button"
import { describeChanges, type Snapshot } from "@/changes"
import { CvPanel, type Bullet, type Job, type Match } from "@/CvPanel"
import { CvExtra, Done, Notes, Notice, Start } from "@/Extras"
import { host } from "@/hosts"
import { checkHealth, checkVersion, readFile, sendJson, type Choice, type Cv, type Result, type Rewrite } from "@/server"

/** What the scores on the screen are about. */
type Input = { cv: Cv; role: string | null; job: string }
type Scores = Input & { general: Result; match: Result | null }
type Better = NonNullable<Bullet["suggestion"]>

// What a bullet needs for each check that it does not pass.
const needs: Record<string, string> = {
  "Starts with a strong action verb": "a strong first verb",
  "Says clearly what was done": "a clear task",
  "Shows a result or purpose": "a result",
  "Contains a real number": "a real number",
  "Is 10 to 28 words long": "10 to 28 words",
  "Avoids weak phrases": "no weak phrases",
}

const listNeeds = (names: string[]) => names.map((name) => needs[name] ?? name).join(", ")

const snapshot = ({ general, match }: Scores): Snapshot => ({ total: general.total, match: match && match.total, bullets: general.bullets })

const messageOf = (error: unknown) => (error as Error).message

/** Ask only for what changed. The second score is quick, because the server remembers the CV. */
async function getScores(want: Input, old: Scores | null): Promise<Scores> {
  await checkVersion()
  const ask = (more: object) =>
    sendJson<Result>("/score", {
      cv_text: want.cv.text,
      layout_warnings: want.cv.warnings && want.cv.warnings.map((warning) => warning.code),
      layout_messages: want.cv.warnings && Object.fromEntries(want.cv.warnings.map(({ code, message }) => [code, message])),
      ...more,
    })
  const sameCv = old?.cv === want.cv
  const general = sameCv && old.role === want.role ? old.general : await ask({ profile: want.role })
  let match: Result | null = null
  if (want.job) match = sameCv && old.job === want.job && old.match ? old.match : await ask({ job_description: want.job })
  return { ...want, general, match }
}

export function App() {
  const [scores, setScores] = useState<Scores | null>(null)
  const [draft, setDraft] = useState<Cv | null>(null) // what the first screen starts with
  const [busy, setBusy] = useState("")
  const [error, setError] = useState("")
  const [done, setDone] = useState("") // what Replace says afterwards
  const [update, setUpdate] = useState("") // what the last change in Word did to the score
  const [health, setHealth] = useState("")
  const [trouble, setTrouble] = useState("") // why changes in Word are not seen
  const [better, setBetter] = useState<Record<string, Better>>({})
  const [session, setSession] = useState(0) // a new one empties every box
  const [refreshes, setRefreshes] = useState(0)

  const input = useRef<Input | null>(null) // what was asked for last
  const shown = useRef<Scores | null>(null)
  const job = useRef("") // kept when another CV opens
  const turn = useRef(0) // so that a late answer never replaces a newer one
  const submitted = useRef(false) // the user pressed Score my CV
  const isOwn = useRef(false) // the user pasted, typed or chose this CV
  const writing = useRef(new Map<string, Promise<string>>())
  const queue = useRef<Promise<unknown>>(Promise.resolve())

  const show = (next: Scores | null) => {
    shown.current = next
    setScores(next)
  }

  /** Score, and return false if something newer took over. */
  async function score(want: Input): Promise<boolean> {
    const mine = ++turn.current
    input.current = want
    setError("")
    setBusy("Scoring…")
    try {
      const next = await getScores(want, shown.current)
      if (mine !== turn.current) return false
      show(next)
      return true
    } catch (problem) {
      if (mine !== turn.current) return false
      input.current = shown.current
      throw problem
    } finally {
      if (mine === turn.current) setBusy("")
    }
  }

  function goToStart(cv: Cv | null, problem = "") {
    turn.current++
    show(null)
    setDraft(cv)
    setUpdate("")
    setBusy("")
    setError(problem)
    setSession((n) => n + 1)
  }

  /** Score a CV, for its best role if none is given. Go back to the first screen if that fails. */
  async function scoreCv(cv: Cv, role: string | null = null) {
    try {
      await score({ cv, role, job: job.current })
    } catch (problem) {
      goToStart(cv, messageOf(problem))
    }
  }

  /** Read what is open in Word or Chrome. Unless asked, never replace the user's own text. */
  async function open(asked: boolean, isReplaced = false) {
    if (!host.read || (!asked && isOwn.current)) return
    const mine = ++turn.current
    if (!shown.current || asked) setBusy(host.kind === "word" ? "Reading the document…" : "Reading this tab…")
    try {
      const { isCv, ...cv } = await host.read()
      if (mine !== turn.current || (!asked && isOwn.current)) return
      const old = input.current?.cv
      const role = host.kind === "word" || old?.text === cv.text ? (input.current?.role ?? null) : null // still the same CV
      if (!asked && old && old.text === cv.text && JSON.stringify(old.warnings) === JSON.stringify(cv.warnings)) {
        // Nothing new, but this turn may have stopped an earlier score.
        setError("")
        if (!sameInput(input.current, shown.current)) await scoreCv(old, role)
        else setBusy("")
        return
      }
      isOwn.current = false
      if (!isReplaced) setDone("")
      if (isCv) {
        const before = shown.current
        await scoreCv(cv, role)
        const after = shown.current
        // Say when and what, because a small change may leave the score the same.
        if (host.kind === "word" && before && after?.cv === cv) {
          const time = new Date().toLocaleTimeString("en-GB")
          setUpdate(before.cv.text === cv.text ? `Read again at ${time}. The text has not changed.` : `Updated at ${time}. ${describeChanges(snapshot(before), snapshot(after))}`)
        }
      } else goToStart(cv, "This does not look like a CV. Check the text, then select Score my CV.")
    } catch (problem) {
      if (mine !== turn.current) return
      if (asked) isOwn.current = false
      if (host.kind === "word" && shown.current) {
        // Word is often busy for a moment. It is still the same CV, so keep its score.
        setBusy("")
        setError(messageOf(problem))
      } else goToStart(null, messageOf(problem))
    }
  }

  const openRef = useRef(open)
  openRef.current = open
  useEffect(() => {
    openRef.current(true)
    return host.watch?.((asked) => openRef.current(asked), setTrouble)
  }, [])

  // Say what is not ready, and keep looking while that may change.
  useEffect(() => {
    let timer: number | undefined
    let stopped = false
    const look = async () => {
      const { message, again } = await checkHealth()
      if (stopped) return
      setHealth(message)
      if (again) timer = window.setTimeout(look, 3000)
    }
    look()
    return () => {
      stopped = true
      clearTimeout(timer)
    }
  }, [session, refreshes, error])

  /** Read and score everything again, but keep the role, the job and the suggestions. */
  async function refresh() {
    setRefreshes((n) => n + 1)
    const old = shown.current
    if (host.read && !(old && isOwn.current)) return open(true)
    try {
      await score({ ...input.current!, cv: { ...old!.cv } }) // a new object, so that nothing is remembered
    } catch (problem) {
      setError(messageOf(problem))
    }
  }

  async function onRole(name: string) {
    const role = scores!.general.roles.find((one) => one.name === name)!
    try {
      await score({ ...input.current!, role: role.id })
    } catch (problem) {
      setError(messageOf(problem))
    }
  }

  async function onMatch(wanted: Job) {
    let text = "text" in wanted ? wanted.text : ""
    if ("url" in wanted) {
      // Only the address is sent, never the CV.
      const page = await sendJson<{ title: string; text: string }>("/job-link", { url: wanted.url })
      text = `${page.title}\n${page.text}`
    }
    const old = job.current
    job.current = text // now, so that typing in Word meanwhile keeps the job
    try {
      await score({ ...input.current!, job: text })
    } catch (problem) {
      job.current = old
      throw problem
    }
  }

  const keyOf = (text: string) => JSON.stringify([text, scores?.job])

  /** Fill in the suggestion, or say why there is none. */
  function onImprove(bullet: Bullet): Promise<string> {
    const key = keyOf(bullet.text)
    const sent = { bullet: bullet.text, job_description: scores!.job }
    const answers = writing.current
    const write = async () => {
      const { new_text: text, new_score: score, message, why, missing } = await sendJson<Rewrite>("/rewrite", sent)
      const needed = missing.length ? `Still missing: ${listNeeds(missing)}.` : ""
      if (text === null || score === null) return `${message} ${needed}`.trim()
      setBetter((old) => ({ ...old, [key]: { text, score, why, missing: needed } }))
      return ""
    }
    let answer = answers.get(key)
    if (!answer) {
      // The language model needs most of the computer, so one at a time.
      answer = queue.current.then(write, write).finally(() => answers.delete(key))
      queue.current = answer.catch(() => {})
      answers.set(key, answer)
    }
    return answer
  }

  /** Other first verbs. They come from a list, so this is quick and works without Ollama. */
  async function onOpenings(wanted: Bullet[]) {
    const sent = { bullets: bullets.map((bullet) => bullet.text), numbers: wanted.map((bullet) => bullet.number - 1) }
    const choices = await sendJson<Choice[]>("/verbs", sent)
    return Object.fromEntries(choices.map(({ bullet, verbs }) => [bullet + 1, verbs]))
  }

  async function onReplace(bullet: Bullet, text: string) {
    setDone(await host.replace!(bullet.text, text))
    await open(false, true)
  }

  // The same line keeps the same id, so that a card stays as it is when the CV is scored again.
  const bullets = useMemo(() => {
    const seen = new Map<string, number>()
    return (scores?.general.bullets ?? []).map(({ text, score, checks }, i): Bullet => {
      const nth = seen.get(text) ?? 0
      seen.set(text, nth + 1)
      const lost = checks.filter((check) => check.points < check.out_of).map(({ name }) => name)
      const suggestion = better[JSON.stringify([text, scores?.job])]
      return { id: String(nth), number: i + 1, text, score, suggestion, reasons: lost.length ? `Needs ${listNeeds(lost)}.` : undefined }
    })
  }, [scores, better])

  // The button that had the keyboard focus is gone, so move on to the result.
  useEffect(() => {
    if (scores && submitted.current) document.querySelector<HTMLElement>("[role=tab][data-state=active]")?.focus()
    submitted.current = false
  }, [scores])

  // An error about the server already says what the health check would.
  const notReady = error === health || error.startsWith("The local server") ? "" : health
  const refreshButton = (
    <Button variant="ghost" size="icon-sm" onClick={refresh} aria-label="Read the CV and score it again" title="Read the CV and score it again">
      <svg aria-hidden viewBox="0 0 24 24" className={busy ? "animate-spin motion-reduce:animate-none" : ""} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M21 12a9 9 0 1 1-2.64-6.36L21 8M21 3v5h-5" />
      </svg>
    </Button>
  )
  if (!scores) {
    return (
      <Start
        key={session} cv={draft} canPaste={host.kind !== "word"} busy={busy} error={error} health={notReady}
        onEdit={() => (isOwn.current = true)}
        onScore={(cv) => {
          submitted.current = true
          isOwn.current = cv !== null
          if (cv) scoreCv(cv)
          else open(true)
        }}
        actions={host.read && refreshButton}
      />
    )
  }

  const { general, match, cv } = scores
  const matched: Match | null = match && {
    jobTitle: match.job_title ?? "this job",
    score: match,
    missing: match.missing_skills.map(({ name, required }) => ({ skill: name, required })),
    keywords: match.keywords,
  }
  return (
    <CvPanel
      key={session}
      fileName={busy || cv.name || "Your CV"}
      roles={general.roles} role={general.profile!.name} cvScore={general} match={matched} bullets={bullets}
      host={host.kind === "word" ? "word" : "chrome"}
      onRole={onRole} onMatch={onMatch} onImprove={onImprove} onOpenings={onOpenings} onReplace={onReplace}
      onFile={async (file) => (await readFile(file)).text}
      notice={<><Notice messages={[notReady, trouble, update]} /><Notice messages={[error]} isError /><Done message={done} onClose={() => setDone("")} /></>}
      checks={general.checks}
      cvExtra={(onJump) => <CvExtra result={general} layout={cv.warnings} onJump={onJump} />}
      jobExtra={match && <Notes notes={match.warnings.filter((note) => note.code !== "layout_unknown")} />}
      actions={
        <>
          {host.kind !== "word" && <Button variant="outline" size="sm" onClick={() => { isOwn.current = true; goToStart(cv) }}>Change CV</Button>}
          {refreshButton}
        </>
      }
    />
  )
}

function sameInput(one: Input | null, other: Input | null) {
  return one?.cv === other?.cv && one?.role === other?.role && one?.job === other?.job
}
