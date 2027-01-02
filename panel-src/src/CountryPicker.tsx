// The country that the CV is for: type to find it, then see its rules and whether the CV follows them.
import { useId, useState } from "react"
import { Button } from "@/components/ui/button"
import { Items } from "@/CvPanel"
import { findCountries, fullName, type Country } from "@/countries"

export type Rule = { name: string; text: string; status: "good" | "improve" | "info"; items: string[] }
export type Advice = { id: string; name: string; rules: Rule[]; source: string; url: string; official: boolean }
export type JobCountry = { id: string; name: string; found: string[] }

const card = "rounded-xl border bg-card"
const marks = {
  good: ["Good", "text-green-700 dark:text-green-400"],
  improve: ["Needs work", "text-yellow-700 dark:text-yellow-400"],
  info: ["", ""],
}

type Props = { all: Country[]; chosen: Advice | null; busy: boolean; onCountry: (id: string | null) => void }

export function CountryCard({ all, chosen, busy, onCountry }: Props) {
  const choose = (id: string | null) => { if (id !== (chosen?.id ?? null)) onCountry(id) }
  const toImprove = chosen?.rules.filter((rule) => rule.status === "improve").length ?? 0
  const state = !chosen ? "Your CV is then scored by that country's custom too."
    : toImprove ? `${toImprove} ${toImprove === 1 ? "thing" : "things"} to change for this country.` : "Your CV follows what we can check."
  return (
    <section className={`p-4 text-sm ${card}`}>
      <CountryBox all={all} chosen={chosen} onChoose={choose} />
      <p role="status" className="mt-2 text-muted-foreground">{busy ? "Scoring…" : state}</p>
      {chosen && (
        <>
          <ul className="mt-3 list-disc space-y-2 pl-4 marker:text-muted-foreground">
            {chosen.rules.map(({ name, text, status, items }) => (
              <li key={name + text}>
                <b className="font-semibold">{name}</b>
                {marks[status][0] && <span className={`ml-2 text-xs font-semibold ${marks[status][1]}`}>{marks[status][0]}</span>}
                <span className="block text-muted-foreground">{text}</span>
                <Items list={items} />
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-muted-foreground">
            {chosen.official ? "From " : "Not an official rule, but "}
            <a href={chosen.url} target="_blank" rel="noreferrer" className="underline underline-offset-2">{chosen.source}</a>.
            ATS software is much the same everywhere. This is about what employers there are used to.
          </p>
        </>
      )}
    </section>
  )
}

/** The chosen country with a search box beside it, and the countries that fit below. Choosing one replaces the last. */
function CountryBox({ all, chosen, onChoose }: { all: Country[]; chosen: Advice | null; onChoose: (id: string | null) => void }) {
  const id = useId()
  const [typed, setTyped] = useState("")
  const [isOpen, setIsOpen] = useState(false)
  const [at, setAt] = useState(0)
  const found: { id: string | null; name: string }[] = [...findCountries(all, typed)]
  // The way back to a score without a country, last so that Enter does not choose it by accident.
  if (chosen && !typed.trim()) found.push({ id: null, name: "No country" })
  const move = (to: number) => {
    setIsOpen(true)
    setAt(to)
    requestAnimationFrame(() => document.getElementById(`${id}-${to}`)?.scrollIntoView({ block: "nearest" }))
  }
  const choose = (country: string | null) => {
    setTyped("")
    setAt(0)
    setIsOpen(false)
    onChoose(country)
  }
  const type = (text: string) => {
    const whole = fullName(all, text)
    if (whole) return choose(whole.id)
    setTyped(text)
    setAt(0)
    setIsOpen(true)
  }
  return (
    <div>
      <div className={chosen ? "flex items-center gap-3" : "space-y-2"}>
        {chosen ? (
          <div className="min-w-0 flex-1">
            <p className="text-muted-foreground">Country</p>
            <h2 className="text-xl leading-tight font-bold">{chosen.name}</h2>
          </div>
        ) : <label htmlFor={id} className="block font-bold">Which country is the job in?</label>}
        <input
          id={id} type="text" role="combobox" autoComplete="off" spellCheck={false} placeholder={chosen ? "Search" : "Type a country, such as India"}
          aria-label={chosen ? "Search for another country" : undefined}
          aria-expanded={isOpen} aria-controls={`${id}-list`} aria-autocomplete="list" aria-activedescendant={isOpen && found.length ? `${id}-${at}` : undefined}
          value={typed}
          onChange={(event) => type(event.target.value)}
          onFocus={() => setIsOpen(true)}
          onClick={() => setIsOpen(true)}
          onBlur={() => setIsOpen(false)}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown") move(isOpen ? Math.min(at + 1, found.length - 1) : at)
            else if (event.key === "ArrowUp") move(Math.max(at - 1, 0))
            else if (event.key === "Enter" && isOpen && found[at]) choose(found[at].id)
            else if (event.key === "Escape") setIsOpen(false)
            else return
            event.preventDefault()
          }}
          className={`h-11 min-w-0 rounded-md border bg-card px-3 text-base outline-none focus-visible:ring-2 focus-visible:ring-primary md:text-sm ${chosen ? "w-1/2" : "w-full"}`}
        />
      </div>
      {isOpen && (
        <ul id={`${id}-list`} role="listbox" aria-label="Countries" className="mt-2 max-h-60 overflow-y-auto rounded-md border bg-card py-1 text-sm">
          {found.map((country, i) => (
            <li key={country.name} id={`${id}-${i}`} role="option" aria-selected={i === at}
              // Before the box loses the focus, which closes the list.
              onMouseDown={(event) => { event.preventDefault(); choose(country.id) }}
              onMouseMove={() => i !== at && setAt(i)}
              className={`cursor-pointer px-3 py-2 ${i === at ? "bg-muted font-semibold" : ""} ${country.id ? "" : "border-t text-muted-foreground"}`}>
              {country.name}
            </li>
          ))}
          {!found.length && <li role="option" aria-selected={false} aria-disabled className="px-3 py-2 text-muted-foreground">This country is not in the list yet.</li>}
        </ul>
      )}
    </div>
  )
}

/** Say where the job seems to be, and offer to check the CV for that country. */
export function JobCountryNote({ job, chosen, busy, onCountry }: { job: JobCountry; chosen: Advice | null; busy: boolean; onCountry: (id: string) => void }) {
  const isSame = chosen?.id === job.id
  return (
    <section className={`space-y-2 p-4 text-sm ${card}`}>
      <h2 className="font-bold">This job seems to be in {job.name}</h2>
      <p className="text-muted-foreground">
        The description says {job.found.map((word) => `“${word}”`).join(", ")}.{" "}
        {isSame ? "Your CV is checked for this country." : chosen ? `Your CV is checked for ${chosen.name} at the moment.` : "Your CV is not checked for a country yet."}
      </p>
      {!isSame && <Button className="w-full" disabled={busy} onClick={() => onCountry(job.id)}>{busy ? "Scoring…" : `Check my CV for ${job.name}`}</Button>}
    </section>
  )
}
