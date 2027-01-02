// Only for the Chrome extension: the CV or job comes from the tab this panel belongs to.
import type { Host, Scored } from "."

// Each tab has its own panel. This lets a panel beside a job ask the others for
// the CV. It only reaches pages of this extension, and nothing is saved.
const CHANNEL = "cv"
const PATIENCE = 400 // for an answer, in milliseconds

export function chromeHost(): Host {
  const tabId = Number(new URLSearchParams(location.search).get("tab"))
  return {
    kind: "chrome",
    async read() {
      // background.js reads the tab.
      const { cv, problem } = await chrome.runtime.sendMessage({ read: tabId })
      if (problem) throw new Error(problem)
      return cv
    },
    findCv() {
      return new Promise((resolve) => {
        const channel = new BroadcastChannel(CHANNEL)
        let latest: Scored | null = null
        channel.onmessage = ({ data }: MessageEvent<{ found?: Scored }>) => {
          if (data.found && (!latest || data.found.at > latest.at)) latest = data.found
        }
        channel.postMessage({ wanted: true })
        setTimeout(() => {
          channel.close()
          resolve(latest && latest.cv)
        }, PATIENCE)
      })
    },
    shareCv(latest) {
      const channel = new BroadcastChannel(CHANNEL)
      channel.onmessage = ({ data }: MessageEvent<{ wanted?: boolean }>) => {
        const found = data.wanted && latest()
        if (found) channel.postMessage({ found })
      }
      return () => channel.close()
    },
    watch(changed) {
      const onMessage = (message: { clicked?: number }) => {
        if (message.clicked === tabId) changed(true)
      }
      const onUpdated = (id: number, change: { status?: string }) => {
        if (id === tabId && change.status === "complete") changed(false)
      }
      chrome.runtime.onMessage.addListener(onMessage)
      chrome.tabs.onUpdated.addListener(onUpdated)
      return () => {
        chrome.runtime.onMessage.removeListener(onMessage)
        chrome.tabs.onUpdated.removeListener(onUpdated)
      }
    },
  }
}
