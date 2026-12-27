"use strict";

const $ = (id) => document.getElementById(id);

const PARTS = {
  job_match: "Job match",
  writing: "Writing",
  ats_format: "ATS format",
  grammar: "Grammar",
};

/** Send something to the local server, and return its answer or throw a clear message. */
async function send(path, body) {
  let response;
  try {
    response = await fetch(path, { method: "POST", body });
  } catch {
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
  if (file.name.toLowerCase().endsWith(".txt")) {
    return { text: await file.text(), warnings: null };
  }
  return send("/extract", file);
}

/** Add an element. Text is never treated as HTML, because it comes from a file. */
function add(parent, tag, text = "", className = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  element.className = className;
  parent.append(element);
  return element;
}

function colour(score) {
  return score < 50 ? "red" : score < 75 ? "amber" : "green";
}

function show(result, layout) {
  $("label").textContent = result.label;
  $("total").textContent = result.total;
  $("circle").className = colour(result.total);
  $("circle").style.setProperty("--score", result.total);
  $("profile").textContent = result.profile ? `Compared with: ${result.profile.name}` : "";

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

  $("bullets").replaceChildren();
  for (const bullet of result.bullets) {
    const row = add($("bullets"), "li");
    add(row, "strong", `${bullet.score}/10`, colour(bullet.score * 10));
    const words = add(row, "div", bullet.text);
    const lost = bullet.checks.filter((check) => check.points < check.out_of);
    if (lost.length) {
      add(words, "p", `Could improve: ${lost.map((check) => check.name).join("; ")}`, "quiet");
    }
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

$("job-file").addEventListener("change", async () => {
  const file = $("job-file").files[0];
  if (!file) return;
  try {
    $("job").value = (await read(file)).text;
    say("Job description added. Check the text in the box.");
  } catch (error) {
    say(error.message, true);
  }
});

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("submit").disabled = true;
  $("result").hidden = true;
  say("Scoring… The first score after starting the server can take about 30 seconds.");
  try {
    const cv = await read($("cv").files[0]);
    const result = await send(
      "/score",
      JSON.stringify({
        cv_text: cv.text,
        job_description: $("job").value,
        layout_warnings: cv.warnings && cv.warnings.map((warning) => warning.code),
      }),
    );
    show(result, cv.warnings);
    say("");
    $("result").scrollIntoView();
  } catch (error) {
    say(error.message, true);
  } finally {
    $("submit").disabled = false;
  }
});
