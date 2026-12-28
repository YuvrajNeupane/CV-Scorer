import type { Cv } from "@/server"
import { chromeHost } from "./chrome"
import { wordHost } from "./word"

/** Where the panel is open. Each place gets the CV in its own way. */
export type Host = {
  kind: "word" | "chrome" | "web"
  /** Return the CV that is open. isCv is false for a page that does not look like one. */
  read?: () => Promise<Cv & { isCv: boolean }>
  /**
   * Call changed() when there may be something new to read, and say if the user asked for it.
   * Call trouble() with a message if looking for changes fails, and with "" when it works again.
   */
  watch?: (changed: (asked: boolean) => void, trouble: (message: string) => void) => () => void
  /** Change one line of the document, and return what to tell the user. */
  replace?: (oldText: string, newText: string) => Promise<string>
}

export const host: Host =
  location.protocol === "chrome-extension:" ? chromeHost()
  : location.pathname.startsWith("/word") ? wordHost()
  : { kind: "web" }
