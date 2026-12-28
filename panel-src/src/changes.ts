// Says in words what a new score changed, because one better bullet in a long CV
// often moves the total by less than a point.
// Nothing is imported here, so that tests/changes.test.mjs can run it alone.

export type Snapshot = {
  total: number // the CV score
  match: number | null // the job match score, or null without a job
  bullets: { text: string; score: number }[]
}

const MOST = 3 // more bullets than this are only counted

export function average(bullets: { score: number }[]): string {
  return bullets.length ? (bullets.reduce((n, b) => n + b.score, 0) / bullets.length).toFixed(1) : "0.0"
}

/** What a comparison found: a bullet from before, one from now, or both if it was edited. */
type Change = { old?: number; now?: number }

export function describeChanges(before: Snapshot, after: Snapshot): string {
  const changes = findChanges(before.bullets, after.bullets)
  const parts = changes.filter((c) => c.now !== undefined).slice(0, MOST).map(({ old, now }) => {
    const score = after.bullets[now!].score
    if (old === undefined) return `Bullet ${now! + 1} is new: ${score} out of 10.`
    const was = before.bullets[old].score
    return was === score ? `Bullet ${now! + 1} was edited: still ${score} out of 10.` : `Bullet ${now! + 1}: ${was} → ${score}.`
  })
  const more = changes.filter((c) => c.now !== undefined).length - parts.length
  if (more) parts.push(`${more} more bullet${more > 1 ? "s" : ""} changed.`)
  const removed = changes.filter((c) => c.now === undefined).length
  if (removed) parts.push(`${removed} bullet${removed > 1 ? "s" : ""} removed.`)
  if (!changes.length) parts.push("No bullet changed.")
  const [was, now] = [average(before.bullets), average(after.bullets)]
  if (was !== now) parts.push(`Bullet average ${was} → ${now}.`)
  parts.push(before.total === after.total ? `CV score still ${after.total}.` : `CV score ${before.total} → ${after.total}.`)
  if (before.match !== null && after.match !== null && before.match !== after.match) parts.push(`Job match ${before.match} → ${after.match}.`)
  return parts.join(" ")
}

function findChanges(before: { text: string }[], after: { text: string }[]): Change[] {
  // The longest list of bullets that both have, in the same order.
  const same = Array.from({ length: before.length + 1 }, () => new Array<number>(after.length + 1).fill(0))
  for (let i = before.length - 1; i >= 0; i--)
    for (let j = after.length - 1; j >= 0; j--)
      same[i][j] = before[i].text === after[j].text ? same[i + 1][j + 1] + 1 : Math.max(same[i + 1][j], same[i][j + 1])

  const changes: Change[] = []
  let olds: number[] = []
  let news: number[] = []
  const pair = () => {
    // Between two unchanged bullets, the lines that share most words are the same line.
    const close = olds
      .flatMap((old) => news.map((now) => ({ old, now, shared: sharedWords(before[old].text, after[now].text) })))
      .filter(({ shared }) => shared >= 0.3)
      .sort((a, b) => b.shared - a.shared)
    for (const { old, now } of close)
      if (olds.includes(old) && news.includes(now)) {
        changes.push({ old, now })
        olds = olds.filter((n) => n !== old)
        news = news.filter((n) => n !== now)
      }
    // One line in the place of one other line was written again.
    if (olds.length === 1 && news.length === 1) changes.push({ old: olds[0], now: news[0] })
    else changes.push(...olds.map((old) => ({ old })), ...news.map((now) => ({ now })))
    olds = []
    news = []
  }
  let [i, j] = [0, 0]
  while (i < before.length || j < after.length) {
    if (i < before.length && j < after.length && before[i].text === after[j].text) {
      pair()
      i++
      j++
    } else if (j >= after.length || (i < before.length && same[i + 1][j] >= same[i][j + 1])) olds.push(i++)
    else news.push(j++)
  }
  pair()
  return changes.sort((a, b) => (a.now ?? Infinity) - (b.now ?? Infinity) || 0)
}

/** How many of the words are in both, from 0 to 1. */
function sharedWords(one: string, other: string): number {
  const [a, b] = [one, other].map((text) => new Set(text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []))
  const shared = [...a].filter((word) => b.has(word)).length
  return shared / Math.max(1, Math.min(a.size, b.size))
}
