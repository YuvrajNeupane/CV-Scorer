// Only for the Chrome extension: the CV comes from the tab this panel belongs to.
import type { Host } from "."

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
