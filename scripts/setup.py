"""Set up CV Scorer in this folder. Run by setup.cmd.

It can be run again at any time, and only does what is missing. Everything it
downloads goes into this folder. Only the Word add-in changes Windows settings,
and only after the user agrees to it.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from packages import check_computer  # noqa: E402

from server import config  # noqa: E402

VENV = ROOT / ".venv"
PYTHON = VENV / "Scripts" / "python.exe"

# Windows normally allows 260 characters, and the longest file name that setup
# adds to this folder has 150.
LONGEST_FOLDER = 100

# Free space needed while setting up, in GB.
BASIC_SPACE = 3
REWRITES_SPACE = 7

CHROME_STEPS = f"""To use it in Chrome, add the extension yourself, because Chrome does not let setup do it:
  1. Go to chrome://extensions and turn on Developer mode. Leave it on.
  2. Select Load unpacked and choose this folder:
     {ROOT / "chrome-extension"}
  3. Select Details under CV Scorer and turn on Allow access to file URLs."""


def main() -> None:
    check_computer()
    check_folder()
    print("CV Scorer setup\n")
    print("Everything is downloaded into this folder. If you stop, open setup.cmd again to continue.")

    wants_rewrites = has_rewrites() or ask(
        "Do you want suggested wording for your bullet points? It is a 4.2 GB download,\n"
        "and everything else works without it."
    )
    wants_word = has_word() and ask(
        "Do you want to use CV Scorer in Microsoft Word? Word needs a security certificate\n"
        "for this computer, and Windows will ask you to trust it."
    )
    check_space(wants_rewrites and not has_rewrites())

    print("\nPython libraries (about 1.3 GB once unpacked)", flush=True)
    if not make_environment():
        raise SystemExit(
            "\nThe Python libraries were not installed, so CV Scorer cannot run yet.\n"
            "Check your internet connection, then open setup.cmd again."
        )
    parts = {
        "Job match by meaning": run("download_model.py"),
        "Grammar": run("download_languagetool.py"),
    }
    if wants_rewrites:
        parts["Suggested wording"] = has_rewrites() or run("download_ollama.py")
    if wants_word:
        parts["Word add-in"] = run("setup_word.py")
    report(parts)


def ask(question: str) -> bool:
    print(f"\n{question}")
    while True:
        answer = input("Type Y for yes or N for no, then press Enter: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False


def has_rewrites() -> bool:
    program = config.OLLAMA_PATH / "ollama.exe"
    return program.exists() and (config.OLLAMA_DATA_PATH / "models" / "manifests").exists()


def has_word() -> bool:
    import winreg

    path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Winword.exe"
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            winreg.CloseKey(winreg.OpenKey(root, path))
            return True
        except FileNotFoundError:
            pass
    return False


def check_folder() -> None:
    advice = "Move this folder somewhere simple, such as C:\\CV-Scorer, then open setup.cmd again."
    if len(str(ROOT)) > LONGEST_FOLDER:
        raise SystemExit(f"The path to this folder is too long for Windows:\n{ROOT}\n{advice}")
    folders = [os.environ.get(name) for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")]
    if any(folder and ROOT.is_relative_to(folder) for folder in folders):
        raise SystemExit(
            "This folder is in OneDrive, which would upload several gigabytes of downloaded "
            f"programs.\n{advice}"
        )


def check_space(with_rewrites: bool) -> None:
    if (config.LANGUAGETOOL_PATH / "languagetool-server.jar").exists() and not with_rewrites:
        return  # the large parts are here already
    needed = BASIC_SPACE + (REWRITES_SPACE if with_rewrites else 0)
    free = shutil.disk_usage(ROOT).free / 1024**3
    if free < needed:
        raise SystemExit(
            f"Setup needs {needed} GB of free space on drive {ROOT.drive}, and there is "
            f"{free:.1f} GB. Free some space, then open setup.cmd again."
        )


def make_environment() -> bool:
    """Install the Python libraries into this folder, not into the user's own Python."""
    if not environment_works():
        subprocess.run([sys.executable, "-m", "venv", "--clear", str(VENV)])
    if not environment_works():
        return False
    # Only ready-made libraries, because building one needs other programs.
    options = ["--only-binary=:all:", "--disable-pip-version-check", "--quiet", "--progress-bar=on"]
    lock = str(ROOT / "requirements-lock.txt")
    return subprocess.run([str(PYTHON), "-m", "pip", "install", *options, "-r", lock]).returncode == 0


def environment_works() -> bool:
    if not PYTHON.exists():
        return False
    check = "import sys, pip; sys.exit(sys.version_info < (3, 12))"
    return subprocess.run([str(PYTHON), "-c", check], stderr=subprocess.DEVNULL).returncode == 0


def run(script: str) -> bool:
    print(flush=True)
    return subprocess.run([str(PYTHON), str(ROOT / "scripts" / script)]).returncode == 0


def report(parts: dict[str, bool]) -> None:
    print("\n----------------------------------------\n")
    failed = [name for name, worked in parts.items() if not worked]
    for name, worked in {"Scoring": True, **parts}.items():
        print(f"  {'Ready     ' if worked else 'NOT READY '} {name}")
    if failed:
        print("\nCV Scorer works without the parts that are not ready. To try them again, check your")
        print("internet connection and open setup.cmd again.")
    print("\nSetup is finished. Open start.cmd to use CV Scorer.\n")
    print(CHROME_STEPS)
    if parts.get("Word add-in"):
        print("\nTo use it in Word, open start.cmd, restart Word, then select CV Scorer on the Home tab.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("\nSetup was stopped. Open setup.cmd again to continue.") from None
