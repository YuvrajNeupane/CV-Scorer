// Everything the panel says to the local server, and the shape of each answer.
import type { Country } from "@/countries"
import type { Advice, JobCountry } from "@/CountryPicker"
import type { Choice as RoleChoice, Finding, Keyword, Opening, Part, Problem, Role } from "@/CvPanel"

export type Note = { code: string; message: string }
/** A CV and what its file looks like, or null for that if it is unknown because the text was pasted. */
export type Cv = { name: string; text: string; warnings: Note[] | null; hasPicture: boolean | null }

/** A job description that was open in Chrome. */
export type JobPage = { title: string; text: string; place: string }

/** The same text that a user would paste. The server takes the last line of it only for the country. */
export const jobText = ({ title, text, place }: JobPage) => `${title}\n${text}${place ? `\nJob location: ${place}` : ""}`

export type Result = {
  total: number
  parts: Part[]
  findings: Finding[]
  roles: Role[]
  field: string
  profile: Role | null
  profiles: RoleChoice[]
  job_title: string | null
  keywords: Keyword[]
  missing_skills: { name: string; required: boolean }[]
  bullets: { text: string; score: number; checks: { name: string; points: number; out_of: number }[] }[]
  grammar_issues: { text: string; message: string; suggestions: string[]; line: string }[]
  checks: Check[]
  country: Advice | null // the rules of the country that was chosen
  countries: Country[]
  job_country: JobCountry | null
  warnings: Note[]
  unavailable: Note[]
}
export type Check = { name: string; status: "good" | "improve" | "unknown"; message: string; items: string[] } & Problem
export type Choice = { bullet: number; verbs: Opening[] } // the bullet is counted from 0
export type Rewrite = { new_text: string | null; new_score: number | null; message: string; why: string[]; missing: string[] }
type Health = { version?: string; grammar: string; ollama: string }

// Inside the extension, the server needs its full address.
const SERVER = location.protocol === "chrome-extension:" ? "http://127.0.0.1:8765" : ""

// The same as in server/config.py. A server that was left open during an update has an older one.
const VERSION = "9"
const OUTDATED =
  "CV Scorer was updated, but the old version is still running. Close the CV Scorer window, open start.cmd again, then try again."

const getHealth = async (): Promise<Health> => (await fetch(`${SERVER}/health`)).json()

/** Send something to the local server, and return its answer or throw a clear message. */
export async function send<T>(path: string, body: BodyInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(SERVER + path, { method: "POST", body })
  } catch {
    throw new Error("The local server is not running. Open start.cmd in the CV Scorer folder, then try again.")
  }
  const answer = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(answer.detail || "Something went wrong. Please try again.")
  return answer
}

/** Stop if the server is too old for this panel. If there is no server, send() explains it. */
export async function checkVersion() {
  const health = await getHealth().catch(() => null)
  if (health && health.version !== VERSION) throw new Error(OUTDATED)
}

export const sendJson = <T>(path: string, body: object) => send<T>(path, JSON.stringify(body))

type Answer = { text: string; warnings: Note[]; has_picture: boolean }
export type Extraction = Omit<Cv, "name">

/** Send a file, or what is open in Word, and return its text and what it looks like. */
export async function extract(data: BodyInit): Promise<Extraction> {
  const { text, warnings, has_picture: hasPicture } = await send<Answer>("/extract", data)
  return { text, warnings, hasPicture }
}

/** Return a file's text, and its layout warnings if the layout can be checked. */
export async function readFile(file: File): Promise<Extraction> {
  let data: ArrayBuffer
  try {
    data = await file.arrayBuffer()
  } catch {
    throw new Error("This file could not be read. Choose it again.")
  }
  if (file.name.toLowerCase().endsWith(".txt")) return { text: new TextDecoder().decode(data), warnings: null, hasPicture: null }
  return extract(data)
}

/** Say what is starting or missing, and whether that may change soon. */
export async function checkHealth(): Promise<{ message: string; again: boolean }> {
  let health: Health
  try {
    health = await getHealth()
  } catch {
    return { message: "The local server is not running. Open start.cmd in the CV Scorer folder.", again: true }
  }
  if (health.version !== VERSION) return { message: OUTDATED, again: true }
  const parts = Object.entries({ Grammar: health.grammar, "Better wording": health.ollama })
  const names = (test: (status: string) => boolean) => parts.filter(([, status]) => test(status)).map(([name]) => name).join(", ")
  const starting = names((status) => status === "starting")
  const missing = names((status) => !["starting", "running"].includes(status))
  const messages = []
  if (starting) messages.push(`Still starting: ${starting}. The first score may take longer.`)
  if (missing) messages.push(`Not available: ${missing}. The rest still works.`)
  return { message: messages.join(" "), again: Boolean(starting) }
}
