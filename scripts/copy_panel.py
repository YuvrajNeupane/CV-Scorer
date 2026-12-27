"""Copy the shared panel into the Chrome extension and the Word add-in.

Chrome only lets an extension use files inside its own folder, and Word needs a
slightly different page. Run this after every change to the panel:
python scripts/copy_panel.py
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROME_FILES = ("index.html", "panel.css", "panel.js")
# Microsoft's own file, which every add-in must load to talk to Word.
OFFICE_JS = "https://officeapis.public.onecdn.static.microsoft/1/office.js"


def word_page() -> str:
    """Return the page for Word: without the CV box, and with Microsoft's file."""
    page = (ROOT / "panel" / "index.html").read_text(encoding="utf-8")
    page, removed = re.subn(r" *<!-- The web page and Chrome.*?</div>\n\n", "", page, flags=re.S)
    assert removed == 1
    changes = {
        # The last slash allows only the files next to office.js.
        "script-src 'self'": f"script-src 'self' {OFFICE_JS.removesuffix('office.js')}",
        " http://127.0.0.1:8765": "",
        'href="panel.css"': 'href="../panel/panel.css"',
        '<script src="panel.js">': (
            f'<script src="{OFFICE_JS}"></script>\n    <script src="../panel/panel.js">'
        ),
    }
    for old, new in changes.items():
        assert page.count(old) == 1, old
        page = page.replace(old, new)
    return page


def copies() -> dict[Path, bytes]:
    """Return every file to write, with what belongs in it."""
    files = {
        ROOT / "chrome-extension" / name: (ROOT / "panel" / name).read_bytes()
        for name in CHROME_FILES
    }
    files[ROOT / "word-addin" / "index.html"] = word_page().encode()
    return files


if __name__ == "__main__":
    for path, content in copies().items():
        path.write_bytes(content)
        print(f"Wrote {path.relative_to(ROOT)}")
