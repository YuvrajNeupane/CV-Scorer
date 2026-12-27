# CV Scorer

CV Scorer is a free, open-source tool that reads your CV in Chrome or Microsoft Word, scores it, and suggests better wording. It runs entirely on your own computer, so your CV is never uploaded anywhere.

> **Status: early development.** The local server, its web page, the Chrome extension and the Word add-in can read and score a CV. This page describes how the finished tool is designed to work. Progress is tracked in the [checklist](CLAUDE.md#progress).

## What it will do

- **Score your CV out of 100**, either against a job description you paste in or against a general profile for your field.
- **Show missing skills** that the job asks for and your CV does not mention. Only add a skill if you really have it.
- **Suggest stronger bullet points**, showing the old and new versions with a score for each.
- **Check grammar** in British English.
- **Check each part of your CV**: name, contact details, sections, job dates, skills and tools, UK conventions, and stock phrases that sound AI-written. This is advice and does not change the score.
- **Warn about layout problems**, such as columns, tables or scanned pages, that can stop software reading your CV properly.

You will see the same panel, and the same score for the same text, in Chrome and in Word. In Word you can replace a line with one click. In Chrome you can copy the suggestion.

## About the score

**The score is our own estimate. It is not the score any employer's applicant tracking system (ATS) would give you.** Use it to compare versions of your CV, not to predict whether you will get an interview.

| Part | Weight | What it measures |
|---|---|---|
| Job match | 50 | Required and preferred skills found, plus similarity of meaning |
| Writing | 25 | How strong your bullet points are |
| ATS format | 15 | Readable text, standard headings and a simple layout |
| Grammar | 10 | Errors relative to the length of the CV |

- The same CV and job description always give the same score. A language model never chooses the number.
- Repeating a keyword earns nothing extra.
- Without a job description, the result is labelled "General score" and is less reliable. The profiles are data analyst, hotel management, IT support and Java full-stack developer.

## About the suggestions

A suggestion must never add a number, skill, employer or result that is not in your original line. Where a result is missing, you will see a placeholder to fill in yourself:

- **Before:** "Responsible for making Power BI reports."
- **After:** "Built Power BI reports for [team], reducing [task] by [add your number]."

Your document only changes when you click **Replace**.

## Privacy

- Your CV text stays on your computer. There are no analytics and no cloud services.
- CV text is not written to logs or saved to disk by the tool.
- The local server accepts connections only from your own computer, and only from this project's extension and add-in.

You will need an internet connection during setup to download the software and language models.

## How it works

A small Python server on your computer does all the work. The Chrome extension and the Word add-in send it text or files and display the result.

```text
Chrome extension ──┐
                   ├──> Local server (127.0.0.1) ──> Score and suggestions
Word add-in ───────┘
```

## What you will need

Windows will be supported first, then macOS.

| Software | Used for | Without it |
|---|---|---|
| Python | The local server | The tool will not run |
| Chrome or Microsoft Word | Reading your CV and showing the panel | You need at least one |
| LanguageTool and Java | Grammar checks. Both are downloaded into the project folder during setup | Everything except grammar still works |
| Ollama | Suggested rewrites. It is downloaded into the project folder during setup | Everything except rewrites still works |
| Node.js | The security certificate that Word requires | Chrome still works |

## Known limits

- **PDFs opened from your computer:** Chrome needs you to turn on "Allow access to file URLs" for the extension. You can also choose the file from the panel.
- **PDFs cannot be edited:** suggestions for a PDF can only be copied.
- **Scanned PDFs:** a scan with no readable text cannot be scored. You will see a warning instead.
- **Recognising a CV:** detection works for CVs in English that use common headings, such as Experience and Education. It can miss a CV with unusual headings or no contact details.
- **Skills:** the tool only knows the skills in its own lists. For a job outside its four fields, it may recognise too few to be reliable, and it will tell you so.
- **Grammar:** unknown words that look like names or tools are not reported, so a misspelt name or tool will be missed. So will some wrong words that are real words, such as "there" for "their".
- **Suggested rewrites:** a suggestion that adds a fact is refused, so some bullets get none. The check compares words, not meaning, so always read a suggestion before you use it.
- **AI-written text:** no tool can prove who wrote a CV. This one only lists stock phrases that are common in AI-written text, and people use them too.
- **UK format:** there is no official UK standard for CVs or for ATS software. The checks follow common UK advice, such as two pages at most and no date of birth. Photos are not checked.
- **CVs on websites:** the extension only checks PDFs opened from your computer by itself. It reads a website, or a PDF on one, only when you click its icon.
- **Opening the panel:** Chrome shows a badge when it detects a CV, but you click to open the panel. In Word, you open the panel yourself or set it to open with a particular document.

## Contributing

[CLAUDE.md](CLAUDE.md) holds the full plan, the scoring rules and the build phases. The project is built one phase at a time, with tests for each.

To run the server from source on Windows, you need Python 3.11 or later. In PowerShell, from the project folder:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python scripts\download_model.py
.venv\Scripts\python scripts\download_languagetool.py
.venv\Scripts\python scripts\download_ollama.py
.venv\Scripts\python -m server.main
```

The third command downloads the 91 MB model that compares meaning, [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), into `models/`. Without it, the job match uses skills only.

The fourth command downloads [LanguageTool](https://languagetool.org) and a copy of Java for it, about 300 MB in total, into `tools/`. Nothing is installed on Windows. Without them, grammar is left out of the score.

The fifth command downloads [Ollama](https://ollama.com) and the [Qwen3 4B](https://ollama.com/library/qwen3) language model, about 4.2 GB in total, also into `tools/`. Without them, there are no suggested rewrites.

Then open <http://127.0.0.1:8765> to use the panel. Paste your CV or choose a file, add a job description if you have one, and select **Score my CV**. Without a job description, you can choose which field to compare your CV with. Press Ctrl+C in PowerShell to stop the server.

### Chrome extension

The extension needs the local server to be running, and Chrome 116 or later.

1. Go to `chrome://extensions` and turn on **Developer mode**. Leave it on, or Chrome turns the extension off.
2. Select **Load unpacked** and choose the `chrome-extension` folder.
3. Select **Details** under CV Scorer and turn on **Allow access to file URLs**, so that it can read PDFs opened from your computer.
4. Select the puzzle icon in the toolbar and pin CV Scorer, so that you can see its badge.

Open a CV saved as a PDF in Chrome. The icon shows a **CV** badge. Select it to open the panel and see the score. If you change the CV and save it again, reload the tab.

The panel is shared with the web page. After changing a file in `panel/`, run `.venv\Scripts\python scripts\copy_panel.py`, then reload the extension.

### Word add-in

The add-in needs the local server to be running, Word for Microsoft 365 on Windows, and [Node.js](https://nodejs.org). Set it up once, from the project folder:

```powershell
.venv\Scripts\python scripts\setup_word.py
```

Word only opens add-ins from a secure address, so this script uses Microsoft's own tool to make a security certificate for your computer. Select **Yes** if Windows asks whether to trust it. The script also tells Word where to find the add-in.

1. Restart the server, then close and reopen Word.
2. Open your CV and select **CV Scorer** on the **Home** tab.
3. The panel reads and scores the document. It does so again about two seconds after you stop typing.
4. Under a bullet, select **Suggest better wording**, then **Copy** or **Replace**. To undo a replacement, click in the document and press Ctrl+Z.

**Reset** clears the job description, the chosen field and the suggestions, then scores the document again. It never changes your document.

- **Renewing the certificate:** it lasts one year. When it expires, the panel stops opening. Run the same command again, then restart the server and Word.
- **Removing the add-in:** run `.venv\Scripts\python scripts\setup_word.py --remove`.
- **Internet connection:** Word add-ins must load a file called `office.js` from Microsoft, so the panel needs a connection to open. Your CV is not sent to Microsoft by this tool.
- **Repeated lines:** if the same line appears twice, Replace does nothing, because it cannot tell which one you mean.

### Command line

To see the text and layout warnings for a file:

```powershell
.venv\Scripts\python -m server.extract private\my-cv.pdf
```

To check whether a file is recognised as a CV:

```powershell
.venv\Scripts\python -m server.detect private\my-cv.pdf
```

To score a CV without the web page, against a job description saved as a PDF, Word or text file:

```powershell
.venv\Scripts\python -m server.score private\my-cv.pdf private\job.txt
```

Leave out the job description to get a general score.

To support a new field of work, add a JSON file to `server/profiles/`, using one of the existing files as a guide.

To run the tests:

```powershell
.venv\Scripts\python -m pytest
```

**Never commit a real CV.** Test files must use invented people, employers and contact details. Keep your own CV in a folder called `private/`, which Git ignores.

## Licence

CV Scorer is released under the [MIT licence](LICENSE).
