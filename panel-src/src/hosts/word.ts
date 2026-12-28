// Only for Word: the CV is the open document, and a line of it can be replaced.
import { send, type Extraction } from "@/server"
import type { Host } from "."
import { watchText } from "./watchText"

export function wordHost(): Host {
  const ready: Promise<void> = (async () => {
    if (typeof Office === "undefined") {
      throw new Error("Word could not load Microsoft's add-in file. Check your internet connection.")
    }
    const { host } = await Office.onReady()
    if (host !== Office.HostType.Word) throw new Error("Open this panel from Word.")
  })()
  ready.catch(() => {}) // read() reports it
  let known: string | null = null // the text at the last read, or null if that failed

  return {
    kind: "word",
    async read() {
      await ready
      let xml: string
      try {
        xml = await Word.run(async (context: any) => {
          const document = context.document.body.getOoxml()
          const text = bodyText(context)
          await context.sync()
          known = text()
          return document.value
        })
      } catch {
        known = null // so that watch() tries again
        throw new Error("Word could not read this document. Select the refresh icon to try again.")
      }
      try {
        const { text, warnings } = await send<Extraction>("/extract", xml)
        return { name: documentName(), text, warnings, isCv: true }
      } catch (problem) {
        known = null
        throw problem
      }
    },
    // Word also has events for changed paragraphs, but they do not come in every
    // document, and then the score never changed.
    watch(changed, trouble) {
      return watchText({
        async look() {
          await ready
          return Word.run(async (context: any) => {
            const text = bodyText(context)
            await context.sync()
            return text()
          })
        },
        known: () => known,
        changed: () => changed(false),
        trouble: (isStuck) =>
          trouble(isStuck ? "Word is not letting the panel read the document, so the score may be old. Close any open box in Word, or select the refresh icon." : ""),
      })
    },
    replace: replaceLine,
  }
}

/** Ask for the text, to read after the next sync. Without lines deleted with Track Changes. */
function bodyText(context: any): () => string {
  const text = context.document.body.getReviewedText("Current")
  return () => text.value
}

function documentName(): string {
  const url: string = Office.context.document?.url ?? ""
  const name = url.split(/[\\/]/).pop() ?? ""
  try {
    return /^https?:/i.test(url) ? decodeURIComponent(name) : name
  } catch {
    return name
  }
}

/** Make text from Word equal to the same text from the server. */
function plain(text: string) {
  return text
    .normalize("NFC")
    .replace(/[\u0000-\u0008\u000e-\u001f\u00ad\u200b-\u200f\u2060\ufeff]/g, "")
    .replace(/\s+/g, " ")
    .trim()
}

// A bullet that was typed as text, instead of one that Word draws.
const TYPED_BULLET = /^\s*(?:[•●▪■◦‣⁃∙·○◆❖➢►➤✓✔\ue000-\uf8ff]|o(?=\s))\s*/

/** Split text after each space, so that the pieces join up to the same text. */
function pieces(text: string): string[] {
  return text.match(/[^ ]* |[^ ]+$/g) || []
}

/** Replace one line, if it is still the same and appears only once. */
async function replaceLine(oldText: string, newText: string): Promise<string> {
  return Word.run(async (context: any) => {
    const paragraphs = context.document.body.paragraphs
    paragraphs.load("items/text")
    await context.sync()
    const same = paragraphs.items.filter(
      ({ text }: { text: string }) => plain(text.replace(TYPED_BULLET, "")) === plain(oldText),
    )
    if (same.length === 0) {
      throw new Error("This line has changed or could not be found, so nothing was replaced.")
    }
    if (same.length > 1) {
      throw new Error("This line appears more than once, so nothing was replaced. Copy it instead.")
    }

    const [paragraph] = same
    const typed = paragraph.text.match(TYPED_BULLET)?.[0] ?? ""
    const wanted = typed + newText
    const words = paragraph.getTextRanges([" "], false)
    words.load("items/text")
    await context.sync()

    // Change only the words in the middle that differ, because the new ones
    // take the formatting of the first word that they replace.
    const before: string[] = words.items.map(({ text }: { text: string }) => text)
    const after = pieces(wanted)
    if (before.join("") === paragraph.text) {
      let start = 0
      while (start < before.length - 1 && before[start] === after[start]) start++
      let end = 0
      while (
        end < Math.min(before.length, after.length) - start &&
        before.at(-1 - end) === after.at(-1 - end)
      ) end++
      const middle = after.slice(start, after.length - end).join("")
      const last = before.length - end - 1
      if (last < start) words.items[start].insertText(middle, "Start")
      else words.items[start].expandTo(words.items[last]).insertText(middle, "Replace")
    } else {
      paragraph.getRange("Content").insertText(wanted, "Replace")
    }
    paragraph.load("text")
    await context.sync()
    if (plain(paragraph.text) !== plain(wanted)) {
      throw new Error("Word changed this line in an unexpected way. Press Ctrl+Z to undo it.")
    }
    return "Replaced. To undo it, click in the document and press Ctrl+Z."
  })
}
