"""Build the shared panel, and copy it into the Chrome extension and the Word add-in.

The source is in panel-src. The built files are part of this repository, so only
someone who changes the panel needs Node.js and this script:
python scripts/build_panel.py
"""

import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "panel-src"
PANEL = ROOT / "panel"
BUILT = ("panel.css", "panel.js", "licences.md")
# Microsoft's own file, which every add-in must load to talk to Word.
OFFICE_JS = "https://officeapis.public.onecdn.static.microsoft/1/office.js"


def source_stamp() -> str:
    """Return a code that changes with any source file, to notice an old build."""
    paths = [*SOURCE.glob("*.json"), *SOURCE.glob("*.ts"), *(SOURCE / "src").rglob("*.*")]
    code = hashlib.sha256()
    for path in sorted(paths, key=lambda path: path.relative_to(SOURCE).as_posix()):
        # Git may change the line endings.
        content = path.read_bytes().replace(b"\r\n", b"\n")
        code.update(f"{path.relative_to(SOURCE).as_posix()} {len(content)} ".encode() + content)
    return code.hexdigest()


def built_stamp() -> str:
    """Return the code of the sources that panel.js was built from."""
    first = (PANEL / "panel.js").read_text(encoding="utf-8").split("\n", 1)[0]
    found = re.search(r"[0-9a-f]{64}", first)
    return found[0] if found else ""


def build() -> None:
    npm = shutil.which("npm")
    if not npm:
        sys.exit("Building the panel needs Node.js. Get it from https://nodejs.org, then try again.")
    if not (SOURCE / "node_modules").is_dir():
        subprocess.run([npm, "ci"], cwd=SOURCE, check=True)
    stamp = source_stamp()
    subprocess.run([npm, "run", "build"], cwd=SOURCE, check=True)
    for name in BUILT:
        text = (PANEL / name).read_text(encoding="utf-8")
        if name == "panel.js":
            text = f"/* Built from panel-src by scripts/build_panel.py. Do not edit. {stamp} */\n{text}"
        (PANEL / name).write_text(text.rstrip() + "\n", encoding="utf-8", newline="\n")


def word_page() -> str:
    """Return the page for Word, which also loads Microsoft's file."""
    page = (PANEL / "index.html").read_text(encoding="utf-8")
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
    # Chrome only lets an extension use files inside its own folder.
    files = {
        ROOT / "chrome-extension" / name: (PANEL / name).read_bytes() for name in ("index.html", *BUILT)
    }
    files[ROOT / "word-addin" / "index.html"] = word_page().encode()
    return files


if __name__ == "__main__":
    build()
    for path, content in copies().items():
        path.write_bytes(content)
        print(f"Wrote {path.relative_to(ROOT)}")
