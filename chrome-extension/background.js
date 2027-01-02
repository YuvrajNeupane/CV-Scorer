"use strict";

// Reads the CV or the job description in a tab. PDFs opened from this computer are checked as soon as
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
  if (response.status === 422 && path === "/job-page") return null; // there is no job on this page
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

/**
 * Runs inside a web page too. Returns the part of it that describes a job, as
 * HTML without scripts, styles or attributes. isSure is true if the website
 * marks that part itself.
 */
function readJob() {
  // The title, the description and the place. Sites change these names now and then, and
  // then the steps further down still find most jobs.
  const places = [
    // LinkedIn, when logged in and when not
    [".job-details-jobs-unified-top-card__job-title", "#job-details, .jobs-description__content",
      ".job-details-jobs-unified-top-card__tertiary-description-container, .job-details-jobs-unified-top-card__primary-description-container"],
    [".top-card-layout__title", ".description__text", ".topcard__flavor--bullet"],
    // Indeed
    ["[data-testid='jobsearch-JobInfoHeader-title'], .jobsearch-JobInfoHeader-title", "#jobDescriptionText",
      "[data-testid='inlineHeader-companyLocation'], [data-testid='job-location']"],
    // Totaljobs and its sister sites
    ["[data-at='header-job-title']", "[data-at='job-ad-content']", "[data-at='metadata-location']"],
    // Any site that follows schema.org
    ["[itemprop='title']", "[itemtype$='/JobPosting'] [itemprop='description']", "[itemprop='jobLocation']"],
  ];
  const FEWEST_WORDS = 60; // the same as in server/job_link.py
  const words = (text) => text.split(/\s+/).filter(Boolean).length;
  const find = (selector) => [...document.querySelectorAll(selector)].find((found) => found.getClientRects().length);

  let title = "";
  let place = "";
  let part = null;
  let isSure = false;
  const chosen = getSelection();
  for (const [name, description, where] of places) {
    const found = find(description);
    if (!found || words(found.innerText) < FEWEST_WORDS) continue;
    title = find(name)?.innerText.split("\n")[0].replace(/\s+- job post$/i, "") ?? "";
    // LinkedIn adds when the job was posted after a dot.
    place = find(where)?.innerText.split(/[\n·]/)[0].trim().slice(0, 200) ?? "";
    part = found;
    isSure = true;
    break;
  }
  if (chosen.rangeCount && words(chosen.toString()) >= FEWEST_WORDS) {
    part = chosen.getRangeAt(0).cloneContents(); // what the user selected is what they want
  } else if (!part && ![...document.scripts].some((data) => /ld\+json/.test(data.type) && /JobPosting/.test(data.text))) {
    // Look for the usual heading, and take the smallest part of the page around it with enough text.
    const isHeading = /^(?:about (?:the|this) (?:job|role)|(?:full )?job description)$/i;
    part = [...document.querySelectorAll("h1, h2, h3, h4, strong, span, div")].find(
      (found) => found.textContent.length < 60 && isHeading.test(found.textContent.trim()) && found.getClientRects().length,
    );
    while (part && part !== document.body && words(part.innerText) < FEWEST_WORDS) part = part.parentElement;
  }

  // Build a small page. Nothing in it runs, and the real page is not changed.
  const page = document.implementation.createHTMLDocument(document.title.replace(/^\(\d+\+?\)\s*/, ""));
  if (part) {
    if (title) page.body.append(Object.assign(page.createElement("h1"), { textContent: title }));
    else for (const heading of document.querySelectorAll("h1")) page.body.append(page.importNode(heading, true));
    const main = page.createElement("main");
    main.append(page.importNode(part, true));
    page.body.append(main);
  } else {
    page.body.append(...[...document.querySelectorAll("script[type*='ld+json']")].map((data) => page.importNode(data, true)));
    page.body.append(...[...document.body.childNodes].map((node) => page.importNode(node, true)));
  }
  const unwanted = "script:not([type*='ld+json']), style, noscript, template, svg, img, picture, video, iframe, [hidden]";
  for (const found of page.querySelectorAll(unwanted)) found.remove();
  for (const element of page.querySelectorAll("*")) {
    for (const { name } of [...element.attributes]) if (name !== "type") element.removeAttribute(name);
  }
  return { isSure, place, html: page.documentElement.outerHTML };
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

/** Return what is in a tab as { name, text, warnings, hasPicture, isCv }, or as { job } if it describes one. */
async function readTab(tabId) {
  const { url, title } = await chrome.tabs.get(tabId);
  const run = async (func) => (await chrome.scripting.executeScript({ target: { tabId }, func }))[0].result;
  const findJob = async ({ html, place }) => {
    const job = await send("/job-page", JSON.stringify({ html }));
    return job && { ...job, place: job.place || place };
  };
  let cv;
  let part = null;
  if (isLocalPdf(url)) {
    if (!(await chrome.extension.isAllowedFileSchemeAccess())) throw new Problem(FILE_ACCESS_OFF);
    cv = await readPdf(url);
  } else {
    let page;
    try {
      page = await run(readPage);
      if (page.type !== "application/pdf") part = await run(readJob);
    } catch {
      const allowed = await chrome.extension.isAllowedFileSchemeAccess();
      throw new Problem(allowed || /^(https?|chrome):/.test(url ?? "") ? NOT_READABLE : FILE_ACCESS_OFF);
    }
    if (part?.isSure) {
      const job = await findJob(part);
      if (job) return { job };
    }
    cv = part ? { text: page.text, warnings: null, has_picture: null } : await readPdf(url);
  }
  const { is_cv: isCv } = await send("/detect", JSON.stringify({ text: cv.text }));
  if (!isCv && part && !part.isSure) {
    const job = await findJob(part);
    if (job) return { job };
  }
  return { name: nameOf(url, title), text: cv.text, warnings: cv.warnings, hasPicture: cv.has_picture, isCv };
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
