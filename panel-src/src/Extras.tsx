// What CvPanel.tsx has no place for: the first screen, the full CV check,
// spelling and grammar, and notes.
import { useState, type ReactNode } from "react"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { GoToBullets, Items, type Problem } from "@/CvPanel"
import { FilePicker } from "@/FilePicker"
import { Footer, Logo, Ring } from "@/Ring"
import { readFile, type Cv, type Note, type Result } from "@/server"

const card = "sheet"

export function Notice({ messages, isError }: { messages: string[]; isError?: boolean }) {
  return (
    <div role="status" className="empty:hidden">
      {messages.filter(Boolean).map((message) => (
        <p key={message} className={`sheet mx-4 mt-4 px-5 py-3 text-sm ${isError ? "text-bad" : ""}`}>{message}</p>
      ))}
    </div>
  )
}

/** Say what Replace did at the bottom of the window, because the line can be anywhere. */
export function Done({ message, onClose }: { message: string; onClose: () => void }) {
  return (
    <div role="status" className="fixed inset-x-3 bottom-3 z-10 empty:hidden">
      {message && (
        <div className="flex items-center justify-between gap-3 rounded-md bg-sun py-2 pl-4 pr-2 text-sm font-medium text-ink shadow-lg">
          {message}
          <Button variant="ghost" size="sm" className="hover:bg-ink/10 hover:text-ink" onClick={onClose}>Close</Button>
        </div>
      )}
    </div>
  )
}

type StartProps = {
  cv: Cv | null // what is in the box already
  canPaste: boolean // Word reads the open document instead
  busy: string
  error: string
  health: string
  job: string // the title of a job that was read and waits for a CV, or nothing
  onEdit: () => void
  onScore: (cv: Cv | null) => void
  actions?: ReactNode
}

/** The screen before there is a score. */
export function Start({ cv, canPaste, busy, error, health, job, onEdit, onScore, actions }: StartProps) {
  const [draft, setDraft] = useState<Cv>(cv ?? { name: "", text: "", warnings: null, hasPicture: null })
  const [fileError, setFileError] = useState("")
  return (
    <div className="flex min-h-full flex-col bg-background text-foreground">
      <header className="flex items-center justify-between gap-3 px-4 py-3">
        <p className="headline"><Logo /></p>
        <div className="flex gap-2">{actions}</div>
      </header>
      {/* The ring is empty until there is a score. */}
      <div className="relative isolate flex-1 overflow-clip pb-8">
      <div aria-hidden className="absolute top-8 left-1/2 -z-10 w-[520px]"><Ring percent={0} level="good" size="large" /></div>
      <h1 className="headline max-w-[11ch] px-4 pt-6 pb-2 text-[2.75rem] leading-none">Your CV, marked line by line</h1>
      <Notice messages={[health, job && `Job read: ${job}. Add your CV to compare them.`]} />
      <form
        className={`m-4 space-y-3 p-5 ${card}`}
        onSubmit={(event) => {
          event.preventDefault()
          setFileError("")
          onScore(canPaste ? draft : null)
        }}
      >
        {canPaste ? (
          <>
            <label htmlFor="cv" className="headline block text-xl">Your CV</label>
            <Textarea
              id="cv" rows={10} required spellCheck={false} autoComplete="off" placeholder="Paste your CV here"
              className="max-h-96 min-h-56 text-base md:text-sm" value={draft.text}
              // The layout of a file says nothing about text that was typed or pasted.
              onChange={(event) => { onEdit(); setDraft({ name: "Pasted CV", text: event.target.value, warnings: null, hasPicture: null }) }}
            />
            <FilePicker
              label="Or choose a file, which also checks the layout" onError={setFileError}
              onFile={async (file) => { onEdit(); setDraft({ name: file.name, ...(await readFile(file)) }); setFileError("") }}
            />
          </>
        ) : (
          <p className="text-lg font-semibold">CV Scorer reads the document that is open in Word.</p>
        )}
        <Button type="submit" variant="main" className="h-12 w-full text-base" disabled={Boolean(busy)}>{busy || "Score my CV"}</Button>
        <p role="status" className={`text-sm empty:hidden ${error || fileError ? "text-bad" : "text-muted-foreground"}`}>
          {error || fileError || (busy && "The first score after starting the server can take about 30 seconds.")}
        </p>
        <p className="text-xs text-muted-foreground">Your CV stays on this computer. It is not saved or uploaded to the internet.</p>
      </form>
      </div>
      <Footer />
    </div>
  )
}

function Section({ title, count, note, children }: { title: string; count: string; note?: string; children: ReactNode }) {
  return (
    <details className={`group text-sm ${card}`}>
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-5 py-4 hover:bg-muted [&::-webkit-details-marker]:hidden">
        <h2 className="headline text-xl">{title}</h2>
        <span className="flex items-center gap-2 text-muted-foreground">
          {count}
          <svg aria-hidden viewBox="0 0 16 16" className="size-4 transition-transform group-open:rotate-180 motion-reduce:transition-none" fill="none" stroke="currentColor" strokeWidth="1.75">
            <path d="m4 6 4 4 4-4" />
          </svg>
        </span>
      </summary>
      <div className="px-5 pb-3">
        {note && <p className="text-muted-foreground">{note}</p>}
        <ul className="divide-y">{children}</ul>
      </div>
    </details>
  )
}

// Plain words, because a coloured label looked like a button.
const marks = {
  good: ["Good", "text-good"],
  improve: ["Needs work", "text-change"],
  unknown: ["Not checked", "text-muted-foreground"],
}

/** Advice that is not part of the score. */
export function CvExtra({ result, layout, onJump }: { result: Result; layout: Note[] | null; onJump: (p: Problem) => void }) {
  const { checks, grammar_issues: issues } = result
  const toImprove = checks.filter((check) => check.status === "improve").length
  return (
    <>
      <Section title="Full CV check" count={toImprove ? `${toImprove} to improve` : "All good"} note="This is advice. It does not change the score.">
        {checks.map(({ name, status, message, items, ...problem }) => (
          <li key={name} className={`relative -mx-5 space-y-1 px-5 py-3 ${problem.bullets.length ? "hover:bg-muted" : ""}`}>
            <span className="flex items-center justify-between gap-3">
              <b className="font-semibold">{name}</b>
              <span className={`shrink-0 text-xs font-semibold ${marks[status][1]}`}>{marks[status][0]}</span>
            </span>
            <span className="block text-muted-foreground">{message}</span>
            <Items list={items} />
            {problem.bullets.length > 0 && <GoToBullets problem={problem} onJump={onJump} />}
          </li>
        ))}
      </Section>
      {issues.length > 0 && (
        <Section title="Spelling and grammar" count={String(issues.length)}>
          {issues.map((issue, i) => (
            <li key={i} className="py-2.5">
              <b className="font-semibold">{issue.text}</b>
              {issue.suggestions.length > 0 && <span>: try “{issue.suggestions.join("” or “")}”</span>}
              <span className="block">{issue.message}</span>
              <span className="block text-muted-foreground">{issue.line}</span>
            </li>
          ))}
        </Section>
      )}
      <Notes notes={[...(layout ?? []), ...result.warnings, ...result.unavailable]} />
    </>
  )
}

export function Notes({ notes }: { notes: Note[] }) {
  if (!notes.length) return null
  return (
    <Section title="Notes" count={String(notes.length)}>
      {notes.map(({ message }) => <li key={message} className="py-2.5 text-muted-foreground">{message}</li>)}
    </Section>
  )
}
