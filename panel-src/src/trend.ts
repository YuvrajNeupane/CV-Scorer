// Compares the scores that were saved. Nothing is imported here, so that
// tests/trend.test.mjs can run it alone.

/** One line of the history, as in server/history.py. */
export type Check = { at: string; cv: string; profile: string; country: string; job: string; cv_score: number; job_score: number | null }

/**
 * The checks for one role and country that changed the CV score, oldest first. Others follow other
 * rules, so they cannot be compared, and a check for another job leaves the CV score as it was.
 */
export const changes = (checks: Check[], { profile, country }: Pick<Check, "profile" | "country">) =>
  checks
    .filter((check) => check.profile === profile && check.country === country)
    .filter((check, i, kept) => check.cv_score !== kept[i - 1]?.cv_score)

/** Where each score goes in a box of this size, with the lowest at the bottom. */
export function points(scores: number[], width: number, height: number, edge: number): [number, number][] {
  const low = Math.min(...scores)
  const range = Math.max(...scores) - low
  const step = (width - 2 * edge) / Math.max(1, scores.length - 1)
  return scores.map((score, i) => [edge + i * step, range ? height - edge - ((score - low) / range) * (height - 2 * edge) : height / 2])
}

/** A change in words, because a colour alone is not clear to everyone. */
export const change = (now: number, before: number) => (now > before ? `up ${now - before}` : now < before ? `down ${before - now}` : "no change")
