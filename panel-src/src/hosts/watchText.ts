// Notices when the text of a document changes, by looking at it again and again.
// Nothing is imported here, so that tests/watch_text.test.mjs can run it alone.

type Options = {
  /** Return the text as it is now. */
  look: () => Promise<string>
  /** The text that was read last, or null if nothing was read yet. */
  known: () => string | null
  /** There is new text to read. */
  changed: () => void
  /** Looking keeps failing, or works again. */
  trouble: (isStuck: boolean) => void
  every?: number // from the end of one look to the start of the next
  patience?: number // give up on one look after this long
}

const FAILURES = 3 // in a row, because Word is also busy for a moment now and then

/** Look until the returned function is called. */
export function watchText({ look, known, changed, trouble, every = 2000, patience = 10_000 }: Options): () => void {
  let timer: ReturnType<typeof setTimeout>
  let stopped = false
  let last: string | null = null
  let failed = 0

  const tick = async () => {
    let late: ReturnType<typeof setTimeout> | undefined
    try {
      const text = await Promise.race([
        look(),
        new Promise<never>((_, reject) => (late = setTimeout(reject, patience))),
      ])
      if (stopped) return
      if (failed >= FAILURES) trouble(false)
      failed = 0
      // The same new text twice means that the user has paused typing.
      if (text !== known() && text === last) changed()
      last = text
    } catch {
      if (stopped) return
      if (++failed === FAILURES) trouble(true)
    } finally {
      clearTimeout(late)
      if (!stopped) timer = setTimeout(tick, every)
    }
  }
  timer = setTimeout(tick, every)
  return () => {
    stopped = true
    clearTimeout(timer)
  }
}
