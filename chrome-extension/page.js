"use strict";

// Only for the Chrome extension: the CV comes from the tab this panel belongs to.

const tabId = Number(new URLSearchParams(location.search).get("tab"));
const box = useCvBox();
const scoreCv = startPanel(box.get, { onReset: () => readTab(true) });

let lastRead = "";
let turn = 0;

/** Read the tab, and score it if it is a CV. */
async function readTab(clicked) {
  // Never replace text that the user changed, unless they ask for it.
  if (!clicked && box.get().text !== lastRead) return;
  const mine = ++turn;
  if (clicked) say("Reading this tab…");
  const { cv, problem } = await chrome.runtime.sendMessage({ read: tabId });
  if (mine !== turn) return;
  if (!clicked && box.get().text !== lastRead) return;
  if (!clicked && cv && cv.text === lastRead) return;

  clear();
  lastRead = cv ? cv.text : "";
  if (cv || !clicked) box.set(cv || { text: "", warnings: null });
  checkHealth();
  if (problem) say(problem, true);
  else if (cv.isCv) await scoreCv();
  else say("This does not look like a CV. Check the text, then select Score my CV.");
}

chrome.runtime.onMessage.addListener((message) => {
  if (message.clicked === tabId) readTab(true);
});
chrome.tabs.onUpdated.addListener((id, change) => {
  if (id === tabId && change.status === "complete") readTab(false);
});
readTab(true);
