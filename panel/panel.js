"use strict";

// The part that Chrome, Word and the web page share. Each of them gets the CV
// in its own way, and then calls startPanel().

// Inside the extension, the server needs its full address.
const SERVER = location.protocol === "chrome-extension:" ? "http://127.0.0.1:8765" : "";

const $ = (id) => document.getElementById(id);

const PARTS = {
  job_match: "Job match",
  writing: "Writing",
  ats_format: "ATS format",
  grammar: "Grammar",
};

// How each result of the full CV check looks, and what a screen reader says.
const MARKS = {
  good: ["✓", "Good", "green"],
  improve: ["!", "Could improve", "amber"],
  unknown: ["?", "Not checked", "quiet"],
};

// Bullets with at least this score, out of 10, are good enough already.
const STRONG = 9;

/** Send something to the local server, and return its answer or throw a clear message. */
async function send(path, body) {
  let response;
  try {
    response = await fetch(SERVER + path, { method: "POST", body });
  } catch {
    checkHealth();
    throw new Error("The local server is not running. Open start.cmd, then try again.");
  }
  const answer = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(answer.detail || "Something went wrong. Please try again.");
  }
  return answer;
}

/** Return a file's text, and its layout warnings if the layout can be checked. */
async function read(file) {
  let data;
  try {
    data = await file.arrayBuffer();
  } catch {
    throw new Error("This file could not be read. Choose it again.");
  }
  if (file.name.toLowerCase().endsWith(".txt")) {
    return { text: new TextDecoder().decode(data), warnings: null };
  }
  return send("/extract", data);
}

let healthTimer;

/** Say which parts are starting or unavailable, and keep checking while that may change. */
async function checkHealth() {
  clearTimeout(healthTimer);
  let health;
  try {
    health = await (await fetch(`${SERVER}/health`)).json();
  } catch {
    $("health").textContent = "The local server is not running. Open start.cmd in the CV Scorer folder.";
    healthTimer = setTimeout(checkHealth, 3000);
    return;
  }
  const parts = { Grammar: health.grammar, "Suggested rewrites": health.ollama };
  const names = (test) => Object.keys(parts).filter((name) => test(parts[name])).join(", ");
  const starting = names((status) => status === "starting");
  const missing = names((status) => !["starting", "running"].includes(status));
  const messages = [];
  if (starting) messages.push(`Still starting: ${starting}. The first score may take longer.`);
  if (missing) messages.push(`Not available: ${missing}. The rest still works.`);
  $("health").textContent = messages.join(" ") || "Everything is ready.";
  if (starting) healthTimer = setTimeout(checkHealth, 3000);
}

/** Add an element. Text is never treated as HTML, because it comes from a file. */
function add(parent, tag, text = "", className = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  element.className = className;
  parent.append(element);
  return element;
}

// What the language model answered, by bullet and job description, so that
// suggestions stay on the screen when the CV is scored again.
let suggestions = new Map();
let rewriting = false;
let redraw = []; // one function for each bullet with a button

/** Add a button under a weak bullet that asks for a better wording. */
function addSuggestion(parent, bullet, job, replace) {
  const key = JSON.stringify([bullet.text, job]);
  const button = add(parent, "button", "Suggest better wording", "small");
  button.type = "button";
  const box = add(parent, "div");
  box.setAttribute("role", "status");

  const draw = () => {
    // The language model needs most of the computer, so one at a time.
    button.disabled = rewriting;
    const answer = suggestions.get(key);
    if (box.answer === answer) return;
    box.answer = answer;
    box.replaceChildren();
    box.className = answer?.new_text ? "suggestion" : "";
    if (answer?.new_text) {
      add(box, "strong", `${answer.new_score}/10`, colour(answer.new_score * 10));
      add(box, "p", answer.new_text);
      addCopy(box, answer.new_text);
      if (replace) addReplace(box, bullet.text, answer.new_text, replace);
    }
    if (answer) add(box, "p", answer.message, answer.failed ? "error" : "quiet");
  };

  button.addEventListener("click", async () => {
    // After a reset there is a new map, so a late answer does not come back.
    const answers = suggestions;
    rewriting = true;
    answers.set(key, { message: "Thinking… This can take a minute or more." });
    redraw.forEach((one) => one());
    try {
      const body = JSON.stringify({ bullet: bullet.text, job_description: job });
      answers.set(key, await send("/rewrite", body));
    } catch (error) {
      answers.set(key, { message: error.message, failed: true });
    } finally {
      rewriting = false;
      redraw.forEach((one) => one());
      // Disabling a button takes the keyboard focus away from it.
      if (document.activeElement === document.body) button.focus({ preventScroll: true });
    }
  });
  redraw.push(draw);
  draw();
}

function addCopy(box, text) {
  const button = add(box, "button", "Copy");
  button.type = "button";
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(text);
      button.textContent = "Copied";
    } catch {
      button.textContent = "Copying is blocked. Select the text instead.";
    }
  });
}

/** Add a button that changes the line in the document. Only Word has it. */
function addReplace(box, oldText, newText, replace) {
  const button = add(box, "button", "Replace");
  button.type = "button";
  const note = add(box, "p");
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      note.textContent = await replace(oldText, newText);
      note.className = "quiet";
    } catch (error) {
      note.textContent = error.message;
      note.className = "error";
      button.disabled = false;
    }
  });
}

function colour(score) {
  return score < 50 ? "red" : score < 75 ? "amber" : "green";
}

function show(result, layout, job, replace) {
  $("label").textContent = result.label;
  $("total").textContent = result.total;
  $("circle").className = colour(result.total);
  $("circle").style.setProperty("--score", result.total);
  $("field").hidden = !result.profile;
  if (result.profile) {
    const chosen = $("profile").value;
    const automatic = chosen ? "Automatic" : `Automatic: ${result.profile.name}`;
    $("profile").replaceChildren();
    for (const { id, name } of [{ id: "", name: automatic }, ...result.profiles]) {
      add($("profile"), "option", name).value = id;
    }
    $("profile").value = chosen;
  }

  $("parts").replaceChildren();
  for (const [name, title] of Object.entries(PARTS)) {
    const value = result.sub_scores[name];
    const box = add($("parts"), "div");
    add(box, "dt", title);
    if (value === null) add(box, "dd", "Not available", "quiet");
    else add(box, "dd", value, colour(value));
  }

  $("checks").replaceChildren();
  for (const check of result.checks) {
    const [mark, label, className] = MARKS[check.status];
    const row = add($("checks"), "li");
    const icon = add(row, "strong", mark, className);
    icon.setAttribute("role", "img");
    icon.setAttribute("aria-label", label);
    const words = add(row, "div");
    add(words, "strong", check.name);
    add(words, "p", check.message, "quiet");
  }

  $("skills").replaceChildren();
  for (const skill of result.missing_skills) {
    add($("skills"), "li", `${skill.name} (${skill.required ? "required" : "preferred"})`);
  }
  $("missing").hidden = result.missing_skills.length === 0;

  const canRewrite = !result.unavailable.some((note) => note.code === "rewrites");
  $("bullets").replaceChildren();
  redraw = [];
  for (const bullet of result.bullets) {
    const row = add($("bullets"), "li");
    add(row, "strong", `${bullet.score}/10`, colour(bullet.score * 10));
    const words = add(row, "div", bullet.text);
    const lost = bullet.checks.filter((check) => check.points < check.out_of);
    if (lost.length) {
      add(words, "p", `Could improve: ${lost.map((check) => check.name).join("; ")}`, "quiet");
    }
    if (canRewrite && bullet.score < STRONG) addSuggestion(words, bullet, job, replace);
  }

  $("issues").replaceChildren();
  for (const issue of result.grammar_issues) {
    const row = add($("issues"), "li");
    add(row, "strong", issue.text);
    if (issue.suggestions.length) add(row, "span", ` → ${issue.suggestions.join(" or ")}`);
    add(row, "p", issue.message);
    add(row, "p", issue.line, "quiet");
  }
  $("grammar").hidden = result.grammar_issues.length === 0;

  $("notes").replaceChildren();
  for (const note of [...(layout || []), ...result.warnings, ...result.unavailable]) {
    add($("notes"), "li", note.message);
  }
  $("result").hidden = false;
}

function say(message, isError = false) {
  $("status").textContent = message;
  $("status").className = isError ? "error" : "";
}

/** Empty the panel, so that an old score is never taken for a new one. */
function clear() {
  $("label").textContent = "No score yet";
  $("total").textContent = "–";
  $("circle").className = "";
  $("circle").style.setProperty("--score", 0);
  $("result").hidden = true;
}

/** Call use() with the text and layout warnings of each file chosen in a file picker. */
function onFile(picker, use) {
  // Without this, choosing the same file again after editing it does nothing.
  picker.addEventListener("click", () => (picker.value = ""));
  picker.addEventListener("change", async () => {
    const file = picker.files[0];
    if (!file) return;
    say("Reading the file…");
    try {
      use(await read(file));
      say("File added. Check the text in the box.");
    } catch (error) {
      picker.value = ""; // the box still has the old text, so do not show the new name
      say(error.message, true);
    }
  });
}

/** Use the box for the CV, which is filled by pasting, by a file or by set(). */
function useCvBox() {
  let warnings = null;
  const get = () => ({ text: $("cv").value, warnings });
  const set = (cv) => {
    $("cv").value = cv.text;
    warnings = cv.warnings;
  };
  // The layout of a file says nothing about text that was typed or pasted.
  $("cv").addEventListener("input", () => (warnings = null));
  onFile($("cv-file"), set);
  return { get, set };
}

/**
 * Make the panel work, and return a function that scores the CV.
 *
 * getCv() returns the CV as { text, warnings }, where the warnings are those of
 * /extract, or null if the layout is unknown. replace(oldText, newText), if
 * given, changes a line of the document and returns a message. onReset() runs
 * after the Reset button has emptied the panel. It never changes the document.
 */
function startPanel(getCv, { replace, onReset }) {
  let latest = 0;

  async function scoreCv() {
    const turn = ++latest;
    $("submit").disabled = true;
    say("Scoring… The first score after starting the server can take about 30 seconds.");
    const job = $("job").value;
    try {
      const cv = await getCv();
      const result = await send(
        "/score",
        JSON.stringify({
          cv_text: cv.text,
          job_description: job,
          profile: $("profile").value || null,
          layout_warnings: cv.warnings && cv.warnings.map((warning) => warning.code),
        }),
      );
      if (turn !== latest) return false;
      show(result, cv.warnings, job, replace);
      say("");
      return true;
    } catch (error) {
      if (turn !== latest) return false;
      clear();
      say(error.message, true);
      return false;
    } finally {
      if (turn === latest) $("submit").disabled = false;
    }
  }

  $("form").addEventListener("submit", async (event) => {
    event.preventDefault();
    clear();
    if (await scoreCv()) $("score").focus();
  });
  $("reset").addEventListener("click", () => {
    latest++; // ignore a score that is still on its way
    suggestions = new Map();
    $("form").reset();
    $("profile").replaceChildren();
    $("submit").disabled = false;
    clear();
    say("");
    checkHealth();
    window.scrollTo(0, 0);
    onReset();
  });
  $("profile").addEventListener("change", scoreCv);
  onFile($("job-file"), ({ text }) => ($("job").value = text));
  checkHealth();
  return scoreCv;
}
