"""Copy the shared panel into the Chrome extension.

Chrome only lets an extension use files inside its own folder. Run this after
every change to the panel: python scripts/copy_panel.py
"""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ("index.html", "panel.css", "panel.js")

if __name__ == "__main__":
    for name in FILES:
        shutil.copyfile(ROOT / "panel" / name, ROOT / "chrome-extension" / name)
        print(f"Copied {name}")
