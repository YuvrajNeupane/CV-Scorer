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

// Bullets with at least this score, out of 10, are good enough already.
const STRONG = 9;

/** Send something to the local server, and return its answer or throw a clear message. */
async function send(path, body) {
  let response;
  try {
    response = await fetch(SERVER + path, { method: "POST", body });
  } catch {
    checkHealth();
    throw new Error("The local server is not running. Start it, then try again.");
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
    $("health").textContent = "The local server is not running. Start it to use this page.";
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

/** Add a button under a weak bullet that asks for a better wording. */
function addSuggestion(parent, bullet, job) {
  const button = add(parent, "button", "Suggest better wording", "small");
  button.type = "button";
  const box = add(parent, "div");
  box.setAttribute("role", "status");
  button.addEventListener("click", async () => {
    // The language model needs most of the computer, so one at a time.
    const buttons = document.querySelectorAll("#bullets button.small");
    buttons.forEach((other) => (other.disabled = true));
    box.replaceChildren();
    add(box, "p", "Thinking… This can take a minute or more.", "quiet");
    try {
      const result = await send(
        "/rewrite",
        JSON.stringify({ bullet: bullet.text, job_description: job }),
      );
      box.replaceChildren();
      if (result.new_text) {
        box.className = "suggestion";
        add(box, "strong", `${result.new_score}/10`, colour(result.new_score * 10));
        add(box, "p", result.new_text);
        const copy = add(box, "button", "Copy");
        copy.type = "button";
        copy.addEventListener("click", async () => {
          try {
            await navigator.clipboard.writeText(result.new_text);
            copy.textContent = "Copied";
          } catch {
            copy.textContent = "Copying is blocked. Select the text instead.";
          }
        });
      }
      add(box, "p", result.message, "quiet");
    } catch (error) {
      box.replaceChildren();
      add(box, "p", error.message, "error");
    } finally {
      buttons.forEach((other) => (other.disabled = false));
      // Disabling a button takes the keyboard focus away from it.
      if (document.activeElement === document.body) button.focus({ preventScroll: true });
    }
  });
}

function colour(score) {
  return score < 50 ? "red" : score < 75 ? "amber" : "green";
}

function show(result, layout, job) {
  $("label").textContent = result.label;
  $("total").textContent = result.total;
  $("circle").className = colour(result.total);
  $("circle").style.setProperty("--score", result.total);
  $("field").hidden = !result.profile;
  if (result.profile) {
    const chosen = $("profile").value;
    $("profile").replaceChildren();
    for (const { id, name } of [{ id: "", name: "Closest to my CV" }, ...result.profiles]) {
      add($("profile"), "option", name).value = id;
    }
    $("profile").value = chosen;
    $("closest").textContent = chosen ? "" : `Closest: ${result.profile.name}`;
  }

  $("parts").replaceChildren();
  for (const [name, title] of Object.entries(PARTS)) {
    const value = result.sub_scores[name];
    const box = add($("parts"), "div");
    add(box, "dt", title);
    if (value === null) add(box, "dd", "Not available", "quiet");
    else add(box, "dd", value, colour(value));
  }

  $("skills").replaceChildren();
  for (const skill of result.missing_skills) {
    add($("skills"), "li", `${skill.name} (${skill.required ? "required" : "preferred"})`);
  }
  $("missing").hidden = result.missing_skills.length === 0;

  const canRewrite = !result.unavailable.some((note) => note.code === "rewrites");
  $("bullets").replaceChildren();
  for (const bullet of result.bullets) {
    const row = add($("bullets"), "li");
    add(row, "strong", `${bullet.score}/10`, colour(bullet.score * 10));
    const words = add(row, "div", bullet.text);
    const lost = bullet.checks.filter((check) => check.points < check.out_of);
    if (lost.length) {
      add(words, "p", `Could improve: ${lost.map((check) => check.name).join("; ")}`, "quiet");
    }
    if (canRewrite && bullet.score < STRONG) addSuggestion(words, bullet, job);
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
 * Make the panel work, and return a function that scores the CV. getCv() returns the CV as { text, warnings }, where the
 * warnings are those of /extract, or null if the layout is unknown.
 */
function startPanel(getCv) {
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
      show(result, cv.warnings, job);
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
  $("profile").addEventListener("change", scoreCv);
  onFile($("job-file"), ({ text }) => ($("job").value = text));
  checkHealth();
  return scoreCv;
}
