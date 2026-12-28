# CV Scorer: project plan and rules

## What we are building

A free, open-source tool that runs entirely on the user's own computer. It reads a CV in Chrome or Microsoft Word, scores it, and suggests better wording.

- **Local server (Python):** does all the thinking.
- **Chrome extension:** reads PDFs and web pages, shows a side panel.
- **Word add-in:** reads the open document, shows the same panel, can replace lines.

Both front ends only send text or files to the server and display the result, so the same CV text gets the same score in both.

## Rules for Claude (follow in every session)

1. Work on **one phase at a time**. Do not start the next until I say the current one passes.
2. Before coding a phase, state briefly which files you will create or change.
3. Write tests with the code. Run them and show the result before saying a phase is done.
4. Explain in simple language how I can test the phase by hand.
5. Do not add features, settings or libraries that are not in this plan without asking.
6. Check current official documentation for Chrome extensions, Office.js, Ollama and LanguageTool rather than relying on memory.
7. If something fails twice, stop, explain the cause and offer options.
8. Commit to Git and push to GitHub after each passing phase. Never commit anything from the `private/` folder. Ask me before any force push.
9. Tick the checklist at the bottom when a phase passes.
10. Use British English in the interface and documentation.

## Non-negotiable product rules

- **Private:** CV text never leaves the computer. No analytics, no cloud APIs. Do not write CV text to logs or disk. The one use of the internet is `/job-link`, which opens a job page only when the user asks, and never sends CV text.
- **No invented facts:** a rewrite must never add a number, skill, employer or result that is not in the original. Where a number is missing, insert `[X%]` or `[number]`.
- **User decides:** never change a document automatically. Only change it when the user clicks Replace.
- **Honest score:** the score is our own estimate, not any employer's real ATS score. Say so in the panel and README.
- **Repeatable score:** scores come from rules and embeddings, never from asking the language model for a number. Same input, same score.

## Technology

| Part | Choice |
|---|---|
| Server | Python, FastAPI, Uvicorn, bound to `127.0.0.1` only |
| PDF text | pdfplumber |
| Word file text | python-docx |
| Meaning match | sentence-transformers, small model, runs on CPU |
| Grammar | LanguageTool, run locally (needs Java), set to en-GB |
| Rewriting | Ollama with a small Qwen or Llama model, name set in config |
| Panel | React, Tailwind and shadcn/ui, built with Vite into one script and one style sheet. No CDN links |
| Chrome extension | Manifest V3, Side Panel API |
| Word add-in | Office.js task pane |
| Tests | pytest |

If Ollama or LanguageTool is not running, the rest must still work and the panel must say which part is unavailable.

## Folder structure

```text
cv-scorer/
  CLAUDE.md
  README.md
  LICENSE              MIT
  .gitignore
  server/
    main.py            API routes
    config.py          port, weights, model names
    extract.py         PDF and DOCX to text
    detect.py          is this a CV?
    keywords.py        skills from job description and CV
    score.py           final score
    bullets.py         score each bullet
    grammar.py         LanguageTool
    rewrite.py         Ollama rewrites and safety checks
    openings.py        other first verbs for a bullet, from a fixed list
    details.py         what earns and loses points
    job_link.py        reads one public job page
    roles.py           picks the likely roles before scoring
    profiles/          one JSON file per role, and general.json for shared skills
  panel-src/           source of the shared interface
  panel/               the built interface, do not edit
  chrome-extension/
  word-addin/
  tests/
    fixtures/          invented CVs only
  scripts/             setup and start scripts
```

`.gitignore` must exclude virtual environments, certificates, keys, models, and a `private/` folder where I keep my real CV for testing. Never commit a real CV.

## API

| Route | Input | Output |
|---|---|---|
| `GET /health` | none | status of server, grammar and Ollama |
| `POST /extract` | PDF or DOCX | text and layout warnings |
| `POST /detect` | text | is_cv, confidence, signals found |
| `POST /score` | CV text, optional job description or profile | total, sub-scores with their points, roles, missing skills, keywords, bullets, warnings |
| `POST /rewrite` | one bullet, optional job description | new bullet, old score, new score |
| `POST /verbs` | all bullets, and which ones to help | up to 5 other first verbs for each, with the new line and its score |
| `POST /job-link` | one public web address | job title and text |

Security: any website can try to call a localhost server. Allow only our own extension and add-in origins, check the Host header, limit upload size, and never use a wildcard CORS setting.

## How it decides a document is a CV

Add points for each signal:

| Signal | Points |
|---|---|
| Each standard heading (Experience, Education, Skills, Summary, Projects, Certifications), maximum 4 counted | 1 each |
| Email or phone near the top | 2 |
| LinkedIn or GitHub link | 1 |
| Two or more date ranges, such as "Jul 2019 – Sep 2025" | 2 |
| Job titles near date ranges | 1 |

Treat it as a CV at 7 points or more **and** at least 2 headings. Otherwise stay quiet. Job adverts also contain words such as "experience" and "skills", so include adverts, cover letters, invoices and essays in the tests. Tune the threshold from test results.

## How the score works

**With a job description**, total out of 100:

| Part | Weight | Measures |
|---|---|---|
| Job match | 50 | required and preferred skills found, plus similarity of meaning |
| Writing | 25 | average bullet score |
| ATS format | 15 | readable text, standard headings, no confusing columns |
| Grammar | 10 | errors relative to length |

**Without a job description**, let the small meaning model and the job titles in the CV pick the likely roles, score only those with the rules, select the best and let the user change it. Use that role's skills for the match part. Never ask the large language model for this: it was slow and its answers changed. Label the result "General score", because it is less reliable than a score against a real job description.

Details:

- Treat synonyms as equal, for example "Power BI" and "PowerBI".
- Required skills count more than preferred ones.
- Repeating a keyword earns nothing extra.
- Ignore names, companies and technical terms in grammar checks.
- There are 39 common UK roles in 9 fields, with ESCO skill names where there is one. A new role should need only a new JSON file.
- Common job titles are mapped to a role, and each title belongs to one role only.
- Show only roles with a fit of 70% or more, at most 5. If there is none, show the best one and say that the CV is not a strong fit yet.

### Bullet score, out of 10

| Check | Points |
|---|---|
| Starts with a strong action verb | 2 |
| Says clearly what was done | 2 |
| Shows a result or purpose | 2 |
| Contains a real number | 2 |
| Sensible length, roughly 10 to 28 words | 1 |
| No weak phrases such as "responsible for" | 1 |

### Rewrites

Structure: **strong verb + the task or problem + tool or method + measurable result**. One precise sentence of about 20 to 28 words, shorter if the original has few facts. British English, no buzzwords or filler.

1. Send the bullet to Ollama with the "no invented facts" rule.
2. Compare numbers, tools and names in the output with the original. Reject anything new.
3. Ask for up to 3 candidates, and score each with the same scorer. A placeholder does not count as a number. Stop early only when no other candidate could score more.
4. Add one version made by rules, so that there is a safe suggestion when every answer is refused.
5. Show the best one. If it scores below 8, also show what is still missing. Never show one that scores lower than the original.
6. Under it, say in a few words why it is better. This comes from the checks, never from the language model.
7. If Ollama or its model is missing, or does not start, say which.

Example:

- Before: "Responsible for making reports."
- After: "Built Power BI reports for [team], reducing [task] by [X%]."
- This is only valid if Power BI is already in the original bullet. Otherwise the tool must be a placeholder too.

## Interface

One simple side panel, identical in Chrome and Word:

1. **My CV:** the roles with a fit of 70% or more, best first, or else the closest one with a note, and a list of all roles by field. Then the score for that role, the full CV check, spelling and notes.
2. **Job match:** paste a link or the description. Then the score for that job, the missing skills (required or nice to have) and the keywords, which are the job's own words for skills the CV already shows. Tell the user to add a skill only if they really have it.
3. **Bullets:** every bullet with its score. **Improve** asks for a better line, then **Copy**, and **Replace** in Word only.

- Score circle: red below 50, amber 50 to 74, green 75 and above. Always show the number too.
- Four small scores: Job match (or Role match), Writing, ATS format, Grammar. Each opens a list of points that adds up to its score.
- Every message about lost points names what is missing (skills, tasks) or the bullets with the problem. **Improve** next to it shows those bullets. Only a real button says Improve.
- For bullets that start with the same word, or with a weak verb, offer 4 or 5 other formal verbs that fit. These come from a fixed list, never from the language model.
- After a change in Word, say when the score was updated and what changed, even if the total is the same.
- No Reset button. The panel scores again by itself, and a small refresh icon is the fallback.
- The language model is only asked after a click on Improve.

No menus, accounts or settings pages in version 1.

## Known platform limits (design around these)

- **Chrome local PDFs:** the user must turn on "Allow access to file URLs" for the extension. Chrome's PDF viewer does not expose its text, so send the PDF file itself to `/extract`. Always offer a file picker as a fallback.
- **Chrome side panel:** it generally needs a user click to open. When a CV is detected, show a badge on the extension icon.
- **Word:** an add-in cannot silently open on every document. The user opens the panel, or sets it to auto-open for a particular document.
- **Word needs HTTPS:** use the free `office-addin-dev-certs` tool (needs Node.js) for a localhost certificate. Certificates expire, so document how to renew them.
- **PDFs cannot be edited here:** offer Copy only.

## Build phases

### Phase 0: Set up
Create folders, Git, virtual environment, `.gitignore`, MIT licence, and a server with `/health`.
**Done when:** the server starts and `/health` responds in the browser.

### Phase 1: Read files
PDF and DOCX extraction, warnings for two columns, tables and scanned PDFs with no text.
**Done when:** text from my own CV is complete and in the right order, or a clear warning appears.

### Phase 2: Detect CVs
**Done when:** at least 10 invented CVs and 10 other documents are classified, with no more than 1 mistake in each group.

### Phase 3: Core scoring
Job match, ATS format and bullet scores, with domain profiles.
**Done when:** a matching CV scores clearly above an unrelated one, the same input always gives the same score, and removing a required skill lowers it.

### Phase 4: Grammar
**Done when:** planted errors are found, names and tools are not flagged, and scoring works with LanguageTool off.

### Phase 5: Rewrites
**Done when:** 20 test bullets produce no invented numbers, tools or employers, and scoring works with Ollama off.

### Phase 6: Shared panel
Build it as a normal web page served by the local server.
**Done when:** I can paste a CV and job description, see a score, and copy a suggestion.

### Phase 7: Chrome extension
First prove that a local PDF can be read. Then add detection, badge and side panel.
**Done when:** a CV PDF shows the badge and score, and an ordinary page stays quiet.

### Phase 8: Word add-in
HTTPS, sideloading, reading the document, rescoring a few seconds after typing stops, and Replace. Read the text from Word every 2 seconds and score only when it changed, because Word does not send its change events for every document. Before replacing, check that the original line has not changed.
**Done when:** editing a bullet updates the score, and Replace changes only that line, keeps its formatting and can be undone.

### Phase 9: Easy installation
One setup script and one start script for Windows first, then macOS. Check for Python, Java, Node.js and Ollama, explain anything missing, and never install system software without asking.
**Done when:** it works from a fresh ZIP on a computer or user account that has never run it.

### Phase 10: Publish on GitHub
README with screenshots, installation, usage, privacy, limits and troubleshooting. Check the licences of all libraries and models. Scan the full Git history for personal data and keys.
**Done when:** someone else can install it using only the README.

## Prompts I will use

Start:
> Read CLAUDE.md. Check which tools are installed on my computer, then plan Phase 0 only. Wait for my approval before writing code.

Each new phase:
> Phase [number] passes. Tick it, commit it, then plan the next phase. Wait for my approval.

When something breaks:
> This failed. I did: [steps]. I expected: [result]. I got: [exact error]. Find the cause first, write a test that reproduces it, then fix it.

## Progress

- [x] Phase 0: Set up
- [x] Phase 1: Read files
- [x] Phase 2: Detect CVs
- [x] Phase 3: Core scoring
- [x] Phase 4: Grammar
- [x] Phase 5: Rewrites
- [x] Phase 6: Shared panel
- [x] Phase 7: Chrome extension
- [x] Phase 8: Word add-in
- [x] Phase 9: Easy installation
- [x] Phase 10: Publish on GitHub
Git workflow: After each phase passes its test, commit with a clear message and push to GitHub. Never commit anything from the private folder. Ask me before any force push.