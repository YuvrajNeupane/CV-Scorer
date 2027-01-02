# CV Scorer

CV Scorer is a free, open-source tool that reads your CV in Chrome or Microsoft Word, scores it, and suggests better wording. It runs on your own computer, so your CV is never uploaded anywhere.

![A CV open in Chrome, with the CV Scorer panel beside it showing how well the CV fits each kind of job](docs/images/chrome.png)

*The CVs in these pictures are invented.*

- [Why local?](#why-local)
- [Install on Windows](#install-on-windows)
- [Use it](#use-it)
- [If something goes wrong](#if-something-goes-wrong)
- [Privacy](#privacy)
- [Known limits](#known-limits)
- [Roadmap](#roadmap)

## Why local?

Most online CV checkers upload your CV to their own servers to score it. CV Scorer works differently:

- **Your CV is never sent anywhere.** It is read and scored on your own computer. [Privacy](#privacy) lists the few times that the tool uses the internet.
- **No sign-up.** There is no account, and nobody asks for your email address.
- **Free.** There is no paid version, and the code is open source under the MIT licence.
- **The score is inside Word.** It updates while you edit your CV, so you do not need to upload a new copy after each change.

## Roadmap

- **Planned:** macOS support, for both Chrome and Word. At the moment, CV Scorer needs Windows.
- **Idea for the future:** scoring a LinkedIn profile as well as a CV. No work on this has started.

## What it does

- **Show which of 39 common UK roles your CV fits best**, and score it out of 100 for that role. You can choose another role.
- **Match your CV with a job**, from a job page that is open in Chrome, a link or a pasted description, with a separate score for that job.
- **Score your CV for a country.** Type a country, such as India or Ireland. You see what employers there expect as a list, and your CV gets points for following it. There are 35: the UK, the 27 EU countries, Iceland, Norway, Switzerland, India, the United States, Canada and Australia.
- **Say which country a job is in**, from its description, and offer to check your CV for that country.
- **Explain every point.** Select one of the smaller scores to see what earned points and what lost them.
- **Show missing skills**, marked as required or nice to have. Only add a skill if you really have it.
- **Show the job's own words** for skills that your CV already has under another name, such as "Entra ID" for "Azure AD".
- **Suggest stronger bullet points**, showing the old and new versions with a score for each.
- **Check grammar** in British English, or with American, Canadian or Australian spelling if you choose that country.
- **Check each part of your CV**: name, contact details, sections, job dates, skills and tools, UK conventions, and stock phrases that sound AI-written. This is advice and does not change the score.
- **Keep a history of your scores** on your computer, as a table and a chart, so that you can see how your CV changes for each role and country.
- **Warn about layout problems**, such as columns, tables or scanned pages, that can stop software reading your CV properly.

You will see the same panel, and the same score for the same text, in Chrome and in Word. In Word you can replace a line with one click. In Chrome you can copy the suggestion.

## About the score

**The score is our own estimate. It is not the score any employer's applicant tracking system (ATS) would give you.** Use it to compare versions of your CV, not to predict whether you will get an interview.

| Part | Weight | What it measures |
|---|---|---|
| Job match or Role match | 50 | Skills found, plus similarity of meaning |
| Writing | 25 | How strong your bullet points are |
| ATS format | 15 | Readable text, standard headings and a simple layout |
| Grammar | 10 | Errors relative to the length of the CV |
| Country, only if you choose one | 15 more | Length, photo, personal details and, in some countries, a line about personal data |

- The same CV and job description always give the same score. A language model never chooses the number.
- Repeating a keyword earns nothing extra.
- With a country, the five parts are scaled so that the total is still out of 100. Without one, the score has four parts.
- The points in each part add up to the total. If grammar is not available, the other parts share its points.
- The fit for a role, in percent, is the same as its Role match.
- The **My CV** score has no job description to go by, so it is less reliable than a **Job match** score. There are 39 roles in nine fields: data; IT; software; business and office; finance; marketing, sales and retail; hospitality; health, care and education; and logistics.
- The panel shows at most five roles, and only those with a fit of 70% or more. If there is none, it shows the closest one and says that your CV is not a strong fit yet.
- A small model on your computer picks the likely roles, and common job titles count too. “Reporting analyst”, for example, counts as data analyst. The percentage comes from skills and similarity of meaning, never from the large language model, so the same CV always gets the same roles.

## About the countries

**ATS software is much the same everywhere. What differs between countries is custom**, such as a photo, a date of birth and the number of pages. The country changes only its own part of the score and the spelling check. Your skills, bullets and ATS format count the same everywhere.

- Each country shows the page that its rules come from. Most are from [EURES](https://eures.europa.eu/living-and-working/living-and-working-conditions_en), the EU's job service. Others are from a government or university careers page. No official page was found for India, so its rules are common advice from career websites, and the panel says so.
- Where a page says nothing about a photo or a date of birth, the panel says that too, and no points are lost.
- In countries where a photo or a date of birth is usual, leaving it out costs no points. It is your choice.
- The rules are in [`server/countries.json`](server/countries.json). They were read in January 2027. Employers differ, so what the job advert asks for always comes first.
- This is about the CV only. It does not say whether you may work in a country.

## About the suggestions

A suggestion must never add a number, skill, employer or result that is not in your original line. Where a result is missing, you will see a placeholder to fill in yourself:

- **Before:** "Responsible for making Power BI reports."
- **After:** "Built Power BI reports for [team], reducing [task] by [X%]."

The tool asks the language model for up to three versions, refuses any that add facts, scores the rest and shows the best one. Below it you can read why it is better. If it scores less than 8 out of 10, you can also see what is still missing, which only you can add.

Your document only changes when you click **Replace**.

## Privacy

- Your CV text stays on your computer. There are no analytics and no cloud services.
- **Opening a job link uses the internet.** If you paste a link and select **Match with my CV**, your computer opens that one page, as a browser would, so the website can see your internet address. Your CV is not sent. To stay offline, paste the job description instead.
- **Reading an open job page stays on your computer.** The extension reads a website only when you select its icon. It sends the page to the local server, not to the internet, and does not save it.
- CV text is not written to logs or saved to disk by the tool.
- **Your score history stays on this computer**, in `history/scores.csv` in the CV Scorer folder. It holds the date, the scores, the role, the country, the job's title and the name of the CV's file, never the text of the CV or the job. You can open it in Excel or delete it. Git ignores it.
- The local server accepts connections only from your own computer, and only from this project's extension and add-in.

You need an internet connection during setup, to download the software and language models. The Word panel also needs one each time it opens, because Word add-ins must load a file from Microsoft. Your CV is not part of either. After that, only opening a job link uses the internet.

## How it works

A small Python server on your computer does all the work. The Chrome extension and the Word add-in send it text or files and display the result.

```text
Chrome extension ──┐
                   ├──> Local server (127.0.0.1) ──> Score and suggestions
Word add-in ───────┘
```

## Install on Windows

You need 64-bit Windows 10 or 11, about 3 GB of free space, or 10 GB with suggested wording, and an internet connection for the setup. It does not work on macOS yet.

1. On the [GitHub page](https://github.com/YuvrajNeupane/CV-Scorer), select **Code**, then **Download ZIP**.
2. Right-click the ZIP file and select **Extract All**. Choose a simple place outside OneDrive, such as `C:\CV-Scorer`.
3. Open the new folder and double-click **setup.cmd**. Answer its questions, then wait. The downloads can take a while. If you stop it, open it again to continue.
4. Double-click **start.cmd**. The panel opens in your browser when it is ready. Keep the window open while you use CV Scorer, and close it to stop.

Windows may warn you about files from the internet. You can read both files in Notepad before you open them. If a window says **Windows protected your PC**, select **More info**, then **Run anyway**.

If you move the folder later, open **setup.cmd** again, and load the Chrome extension again from the new place.

Setup keeps its downloads in this folder, and asks before it installs anything on Windows:

| Part | What setup does | Without it |
|---|---|---|
| Python 3.12 to 3.15 | Offers to install Python 3.13 if you have none of these | The tool will not run |
| LanguageTool and Java | Downloads both into the folder | Everything except grammar still works |
| Ollama and a language model | Asks first, because it is a 4.2 GB download into the folder | Everything except suggested wording still works |
| Word add-in | Asks first, if you have Word. It makes a security certificate for your computer, and Windows asks you to trust it | Chrome and the web page still work |
| Node.js | Needed for the Word certificate. If you do not have it, a copy is downloaded into the folder | |

### Chrome extension

The extension needs Chrome 116 or later, and **start.cmd** to be running. Chrome does not let setup add it, so do this once:

1. Go to `chrome://extensions` and turn on **Developer mode**. Leave it on, or Chrome turns the extension off.
2. Select **Load unpacked** and choose the `chrome-extension` folder.
3. Select **Details** under CV Scorer and turn on **Allow access to file URLs**, so that it can read PDFs opened from your computer.
4. Select the puzzle icon in the toolbar and pin CV Scorer, so that you can see its badge.

Open a CV saved as a PDF in Chrome. The icon shows a **CV** badge. Select it to open the panel and see the score. If you change the CV and save it again, reload the tab.

To compare it with a job, open the job in another tab, such as on LinkedIn or Indeed, and select the icon there too. Keep the CV's tab and its panel open, so that the new panel can use the same CV. Otherwise, it asks you for the CV.

### Word add-in

The add-in needs Word for Microsoft 365 on Windows, and **start.cmd** to be running. If you said no to Word during setup, open **setup.cmd** again.

1. Open **start.cmd**, then close and reopen Word.
2. Open your CV and select **CV Scorer** on the **Home** tab.
3. The panel reads and scores the document. It then looks at the text every two seconds, and scores it again when it has changed and you have stopped typing. A line at the top then says what changed, such as “Updated at 16:28:36. Bullet 2: 5 → 7. CV score still 67.” In a long CV, one bullet often moves the total by less than a point. For a change in a text box, a header or a footer, select the refresh icon in the top corner.
4. Under **Bullets**, select **Improve**, then **Copy** or **Replace**. After Replace, the CV is scored again. To undo it, click in the document and press Ctrl+Z.

- **Renewing the certificate:** it lasts one year. When it expires, the panel stops opening. Open **setup.cmd** again and say yes to Word, then restart CV Scorer and Word.
- **Internet connection:** Word add-ins must load a file called `office.js` from Microsoft, so the panel needs a connection to open. Your CV is not sent to Microsoft by this tool.
- **Shared folder:** you can also let Word install the add-in from a shared folder, as Microsoft describes for [testing add-ins](https://learn.microsoft.com/en-us/office/dev/add-ins/testing/create-a-network-shared-folder-catalog-for-task-pane-and-content-add-ins). It needs administrator rights. Run `.venv\Scripts\python scripts\setup_word.py --shared-folder` in PowerShell and select **Yes**. Then restart Word and, once, select **Home** > **Add-ins** > **More Add-ins** (or **Advanced**) > **SHARED FOLDER** > **CV Scorer** > **Add**. Only your account can open the folder, and the firewall stays as it was. If you move the CV Scorer folder, run the command again.
- **Repeated lines:** if the same line appears twice, Replace does nothing, because it cannot tell which one you mean.

## Use it

The panel is the same in Chrome, in Word and on the web page that **start.cmd** opens.

1. **Give it your CV.** Chrome and Word read the CV that is open. On the web page, paste it or choose a file, then select **Score my CV**. The first score after starting can take 30 seconds or more.
2. **Country**, at the top of **My CV**, is optional. Type the first letters, such as “ind” for India, and select the country, or type its whole name. To change it, search for another country in the box beside it. To score without a country, select **No country** at the end of the list. The country's rules appear as a list that says what to change. In Word, the list and the score are updated while you edit.
3. **My CV** shows the roles that your CV fits well, and scores it for the best one. Select another role, or choose any of the 39 from the list, to score it for that. Red is below 50, amber is 50 to 74, and green is 75 or more. **What is wrong** names the missing skills and tasks, and the bullets with each problem. Select **Improve** next to a message to see only those bullets. Select one of the smaller scores to see all of its points. The full CV check and any spelling mistakes are below.
4. **Job match** compares your CV with one job. In Chrome, open the job and select the CV Scorer icon. The panel reads the description from the page, even if you had to log in to see it. For the next job, open it and select the icon again. Select **Change job** to see or correct the text that was read. If it is wrong, select the description on the page with your mouse, then select the icon. You can also paste a link or the whole description, or choose a file, then select **Match with my CV**. A message that holds one link, such as a shared job, works too. Some job sites, such as Indeed, IrishJobs and Glassdoor, block links, and LinkedIn does at times. The tool does not get around that, so open the page in Chrome, then copy and paste it. If the description says where the job is, the panel names the country, and one button checks your CV for it.
5. **Bullets** lists every bullet point about your work, with a score out of 10. Select **Improve** to ask for a better version, which can take a minute. If Ollama or its language model is missing, a message under the bullet says so. For bullets that start with the same word or with a weak verb, the panel also offers up to five other verbs. They come from a fixed list and need no Ollama. Choose one only if it says what you really did. Fill in the yellow parts with your own facts, then use **Copy**, or **Replace** in Word.
6. **History** shows every score that you checked: when, for which role, country and job, and how much. A chart compares the scores for the same role and country, and the last score and the one now are at the top of the panel. A score is added a few seconds after it stops changing.

![The My CV, Job match and Bullets tabs](docs/images/tabs-light.png)

*The pictures are from version 1.1.0, before the country box and the **History** tab were added.*

The panel is light or [dark](docs/images/tabs-dark.png), like Windows or Chrome.

**The refresh icon** in the top corner reads the CV and scores it again. You rarely need it, because the panel notices changes in Word by itself. It keeps your role, your job and any suggestions, and it never changes your document.

## If something goes wrong

| Problem | What to do |
|---|---|
| "The local server is not running" | Open **start.cmd** and keep its window open |
| "Another program is using port 8765" | Restart your computer, then open **start.cmd** again. If you use another Windows account, close CV Scorer there first |
| Setup says that a part is not ready | Check your internet connection, then open **setup.cmd** again. It only does what is missing |
| Setup says that the path is too long, or the folder is in OneDrive | Move the folder to a simple place, such as `C:\CV-Scorer`, and open **setup.cmd** again |
| Chrome shows no **CV** badge | Turn on **Allow access to file URLs** for the extension, then reload the tab. If there is still no badge, select the icon anyway, or choose the file in the panel |
| Chrome turned the extension off | Turn on **Developer mode** in `chrome://extensions` |
| **CV Scorer** is not on Word's **Home** tab | Open **setup.cmd** again and say yes to Word. Then close every Word window and open Word again |
| The Word panel is empty or shows an error | Check that **start.cmd** is running and that you are online, then close and reopen the panel. If it worked for a year and then stopped, [renew the certificate](#word-add-in) |
| "Not available: Grammar" or "Better wording" | Open **setup.cmd** again to add that part. The rest works without it |
| Suggestions are slow | The language model runs on your own processor. Close other large programs, because it needs about 3 GB of free memory |
| A job link does not work | The site blocks other programs, needs a login, or shows the job in a way that cannot be read. Open the job in Chrome and select the CV Scorer icon, or paste the description |
| The panel reads the wrong job or text | Wait until the job has loaded, select its description with your mouse, then select the CV Scorer icon again |
| The score looks too low | Check which role is selected under **My CV**, or match your CV with a real job |

If this does not help, [open an issue](https://github.com/YuvrajNeupane/CV-Scorer/issues). Describe the problem, but **never post your CV**, because issues are public.

## Remove it

If you set up Word, first open PowerShell in the CV Scorer folder and run this command. It removes the add-in, the certificate and the shared folder, if you use one:

```powershell
.venv\Scripts\python scripts\setup_word.py --remove
```

Then remove the extension from `chrome://extensions` and delete the folder. If setup installed Python and you no longer want it, remove it in Windows **Settings**.

## Known limits

- **PDFs opened from your computer:** Chrome needs you to turn on "Allow access to file URLs" for the extension. You can also choose the file from the panel.
- **PDFs cannot be edited:** suggestions for a PDF can only be copied.
- **Scanned PDFs:** a scan with no readable text cannot be scored. You will see a warning instead.
- **Recognising a CV:** detection works for CVs in English that use common headings, such as Experience and Education. It can miss a CV with unusual headings or no contact details.
- **Skills:** the tool only knows the skills in its own lists. For a job outside its 39 roles, it may recognise too few to be reliable, and it will tell you so.
- **Grammar:** unknown words that look like names or tools are not reported, so a misspelt name or tool will be missed. So will some wrong words that are real words, such as "there" for "their".
- **Suggested rewrites:** a suggestion that adds a fact is refused, so some bullets get none. The check compares words, not meaning, so always read a suggestion before you use it.
- **AI-written text:** no tool can prove who wrote a CV. This one only lists stock phrases that are common in AI-written text, and people use them too.
- **UK format:** there is no official UK standard for CVs or for ATS software. Without a country, the checks follow common UK advice, such as two pages at most and no date of birth.
- **Length:** the number of pages is worked out from the number of words, about 500 on a page, because Word does not tell an add-in how many pages there are.
- **Photos:** the tool sees that there is a picture about the size of a photo, but not what it shows. A logo of that size counts too. Pasted text is not checked.
- **Languages:** the tool reads CVs in English only. For a CV in another language, use the list of rules, not the score.
- **Job links:** in January 2027, job pages on Reed, jobs.ch, Greenhouse and Ashby could be read from a link. Indeed, Glassdoor, Seek, IrishJobs, Jobs.ie, Totaljobs and Stepstone blocked it, and LinkedIn did at times. This can change.
- **Country of a job:** the tool looks for places and currencies in the description. If it names several countries, the panel does not guess.
- **Suggested wording** stays in British English for every country.
- **CVs on websites:** the extension only checks PDFs opened from your computer by itself. It reads a website, or a PDF on one, only when you click its icon.
- **Windows accounts:** only one Windows account can use CV Scorer at a time. Close it before you switch to another account.
- **Opening the panel:** Chrome shows a badge when it detects a CV, but you click to open the panel. In Word, you open the panel yourself.

## Contributing

[CLAUDE.md](CLAUDE.md) holds the full plan, the scoring rules and the build phases. The project is built one phase at a time, with tests for each.

To run the server from source on Windows, you need Python 3.12 to 3.15. In PowerShell, from the project folder:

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

Then open <http://127.0.0.1:8765> to use the panel. Press Ctrl+C in PowerShell to stop the server.

The panel is written in React, Tailwind CSS and shadcn/ui, in `panel-src/`. The built files are part of this repository, so you need [Node.js](https://nodejs.org) only to change the panel. After a change, run `.venv\Scripts\python scripts\build_panel.py`. It builds the panel for the web page, Chrome and Word. Then reload the extension. Do not edit `panel/panel.js` or `panel/panel.css`, because the next build replaces them.

To change a library, edit `requirements.txt`, and put the exact versions that you tested in `requirements-lock.txt`.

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

To support a new role, add a JSON file to `server/profiles/`, using one of the existing files as a guide. `titles` lists common job titles that count as the role, and each title belongs to one role only. A skill that several roles share is described once, in `general.json`, and the other files only name it. For each skill, `esco` is its official name in ESCO, the European list of skills, if there is one. `also` lists other names that mean exactly the same, which the panel may suggest as the job's own words. `related` lists names that count as the skill but mean something slightly different, and these are never suggested.

To run the tests:

```powershell
.venv\Scripts\python -m pytest
```

The tests for the panel need Node.js:

```powershell
node --test tests/*.mjs
```

**Never commit a real CV.** Test files must use invented people, employers and contact details. Keep your own CV in a folder called `private/`, which Git ignores.

## Licence

CV Scorer is released under the [MIT licence](LICENSE). The libraries in the panel, and the programs, libraries and models that setup downloads, have their own licences, listed in [THIRD-PARTY-LICENCES.md](THIRD-PARTY-LICENCES.md).

This service uses the ESCO classification of the European Commission. The role files contain ESCO skill names that were chosen and adapted for CV Scorer, together with our own words. The tool itself never contacts ESCO.

CV Scorer is an independent project. It is not made, supported or endorsed by Microsoft or Google.
