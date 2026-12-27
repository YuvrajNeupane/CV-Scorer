"""Download the grammar checker, and a copy of Java for it, into the tools folder.

    python scripts/download_languagetool.py

Nothing is installed on the computer, and any Java that is already installed
stays as it is. For now this works on 64-bit Windows only.
"""

import hashlib
import platform
import shutil
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import config  # noqa: E402

# The checksums make sure that everyone gets exactly the same files.
LANGUAGETOOL_URL = "https://languagetool.org/download/LanguageTool-6.6.zip"
LANGUAGETOOL_SHA256 = "53600506b399bb5ffe1e4c8dec794fd378212f14aaf38ccef9b6f89314d11631"
JAVA_URL = (
    "https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/"
    "OpenJDK21U-jre_x64_windows_hotspot_21.0.13.1_2.zip"
)
JAVA_SHA256 = "e15ee1e54a5a3b38027a09cedfa87bc3348d7dd3ce50866dd3d9671d7fffc6c1"


def main() -> int:
    if platform.system() != "Windows" or platform.machine().upper() != "AMD64":
        print("This script supports 64-bit Windows only for now.")
        return 1
    config.TOOLS_PATH.mkdir(exist_ok=True)
    install("LanguageTool (252 MB)", LANGUAGETOOL_URL, LANGUAGETOOL_SHA256, config.LANGUAGETOOL_PATH)
    install("Java (49 MB)", JAVA_URL, JAVA_SHA256, config.JAVA_PATH.parent.parent)
    print("Done.")
    return 0


def install(name: str, url: str, checksum: str, folder: Path) -> None:
    if folder.exists():
        print(f"{name} is already in {folder}")
        return

    package = folder.with_name(f"{folder.name}.zip")
    if not package.exists() or sha256(package) != checksum:
        print(f"Downloading {name}")
        with urllib.request.urlopen(url, timeout=60) as response, package.open("wb") as file:
            shutil.copyfileobj(response, file)
        if sha256(package) != checksum:
            package.unlink()
            raise SystemExit(f"{name} did not download correctly. Please try again.")

    print(f"Unpacking {name}")
    unpacked = folder.with_name(f"{folder.name}-unpacking")
    shutil.rmtree(unpacked, ignore_errors=True)
    with zipfile.ZipFile(package) as archive:
        archive.extractall(unpacked)
    # Both packages hold a single folder. Moving it last means that a folder
    # with the final name is always complete.
    move(next(unpacked.iterdir()), folder)
    unpacked.rmdir()
    package.unlink()


def move(source: Path, target: Path) -> None:
    """Rename a folder. Antivirus software can hold new files for a few seconds."""
    for _ in range(30):
        try:
            source.rename(target)
            return
        except PermissionError:
            time.sleep(1)
    raise SystemExit(f"Windows would not allow {target} to be created. Please try again.")


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


if __name__ == "__main__":
    sys.exit(main())
