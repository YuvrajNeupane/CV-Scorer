// Finds a job link in what was pasted. Nothing is imported here, so that
// tests/link.test.mjs can run it alone.

const LINK = /https?:\/\/[^\s<>"“”]+/gi
const WITHOUT_HTTPS = /^(?:[a-z0-9-]+\.)+[a-z]{2,}\/\S+$/i // such as www.example.com/job/1
const MOST_WORDS = 40 // a longer text is a job description that only holds a link

/** The one link in the text, also in a shared message such as "See this job: https://…", or nothing. */
export function findLink(text: string): string | undefined {
  const pasted = text.trim()
  if (WITHOUT_HTTPS.test(pasted)) return `https://${pasted}`
  const links = new Set((pasted.match(LINK) ?? []).map((link) => link.replace(/[.,;:!?)\]'’]+$/, "")))
  return links.size === 1 && pasted.split(/\s+/).length <= MOST_WORDS ? [...links][0] : undefined
}
