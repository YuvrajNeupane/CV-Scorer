"use strict";

// Reads the CV in a tab. PDFs opened from this computer are checked as soon as
// they open. Anything on a website is only read after a click on the icon.

const SERVER = "http://127.0.0.1:8765";
const MOST_BYTES = 10 * 1024 * 1024; // the server's limit

/** An error with a message that is safe and useful to show in the panel. */
class Problem extends Error {}

async function send(path, body) {
  let response;
  try {
    response = await fetch(SERVER + path, { method: "POST", body });
  } catch {
    throw new Problem(
      "The local server is not running. Open start.cmd, then click the CV Scorer icon again.",
    );
  }
  const answer = await response.json().catch(() => ({}));
  if (!response.ok) throw new Problem(answer.detail || "Something went wrong. Please try again.");
  return answer;
}

function isLocalPdf(url) {
  return URL.canParse(url) && /^file:.*\.pdf$/i.test(new URL(url).protocol + new URL(url).pathname);
}

/** Read a PDF as text, with the layout warnings of the server. */
async function readPdf(url) {
  let file;
  try {
    file = await (await fetch(url, { credentials: "include" })).blob();
  } catch {
    throw new Problem("This PDF could not be read. Choose the file below instead.");
  }
  if (file.size > MOST_BYTES) throw new Problem("This file is too large. The limit is 10 MB.");
  return send("/extract", file);
}

/** Runs inside a web page, so it cannot use anything else in this file. */
function readPage() {
  // Browsers draw bullet symbols without adding them to the text.
  // Menus are lists too, but their items are links and not part of a CV.
  const isMenu = (item) =>
    item.closest("nav, header, footer") || item.querySelector("a")?.innerText.trim() === item.innerText.trim();
  const items = [...document.querySelectorAll("li")].filter((item) => !isMenu(item));
  const starts = new Set(items.map((item) => item.innerText.trim().split("\n")[0].trim()));
  const text = (document.body?.innerText ?? "")
    .split("\n")
    .map((line) => (starts.has(line.trim()) && /^[\p{L}\p{N}]/u.test(line.trim()) ? `• ${line.trim()}` : line))
    .join("\n");
  return { type: document.contentType, text };
}

/** Return the name of the file in a tab, or else the title of the page. */
function nameOf(url, title) {
  try {
    const file = decodeURIComponent(new URL(url).pathname.split("/").pop());
    if (/\.pdf$/i.test(file)) return file;
  } catch {
    // Not a normal address, so use the title.
  }
  return title ?? "";
}

/** Return what is in a tab as { name, text, warnings, isCv }. */
async function readTab(tabId) {
  const { url, title } = await chrome.tabs.get(tabId);
  let cv;
  if (isLocalPdf(url)) {
    if (!(await chrome.extension.isAllowedFileSchemeAccess())) throw new Problem(FILE_ACCESS_OFF);
    cv = await readPdf(url);
  } else {
    let page;
    try {
      [{ result: page }] = await chrome.scripting.executeScript({ target: { tabId }, func: readPage });
    } catch {
      const allowed = await chrome.extension.isAllowedFileSchemeAccess();
      throw new Problem(allowed || /^(https?|chrome):/.test(url ?? "") ? NOT_READABLE : FILE_ACCESS_OFF);
    }
    cv = page.type === "application/pdf" ? await readPdf(url) : { text: page.text, warnings: null };
  }
  const { is_cv: isCv } = await send("/detect", JSON.stringify({ text: cv.text }));
  return { name: nameOf(url, title), text: cv.text, warnings: cv.warnings, isCv };
}

const NOT_READABLE =
  "This page cannot be read. Click the CV Scorer icon to try again, or paste your CV below.";
const FILE_ACCESS_OFF =
  "Chrome does not let CV Scorer read files yet. Go to chrome://extensions, select Details under " +
  "CV Scorer, turn on “Allow access to file URLs”, then open your PDF again. " +
  "You can also choose the file below.";

/** Show the badge if a PDF from this computer is a CV. Stay quiet about any problem. */
async function check(tabId, url) {
  let isCv = false;
  try {
    ({ isCv } = await readTab(tabId));
    // The tab may show something else by now.
    if ((await chrome.tabs.get(tabId)).url !== url) return;
  } catch {
    // Such as when the server is off. The panel explains it after a click.
  }
  await chrome.action.setBadgeText({ tabId, text: isCv ? "CV" : "" }).catch(() => {});
}

chrome.tabs.onUpdated.addListener((tabId, change, tab) => {
  if (change.status === "complete" && isLocalPdf(tab.url)) check(tabId, tab.url);
});

chrome.runtime.onInstalled.addListener(async () => {
  for (const tab of await chrome.tabs.query({})) {
    if (isLocalPdf(tab.url)) check(tab.id, tab.url);
  }
});

chrome.action.onClicked.addListener((tab) => {
  // Nothing may be awaited before open(), or Chrome no longer sees the click.
  chrome.sidePanel.setOptions({ tabId: tab.id, path: `index.html?tab=${tab.id}`, enabled: true });
  chrome.sidePanel.open({ tabId: tab.id }).catch(() => {});
  // A panel that is already open reads the tab again. A new one does so itself.
  chrome.runtime.sendMessage({ clicked: tab.id }).catch(() => {});
});

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (!message.read) return false;
  readTab(message.read).then(
    (cv) => reply({ cv }),
    (error) =>
      reply({ problem: error instanceof Problem ? error.message : "This page could not be read." }),
  );
  return true; // the reply comes later
});
