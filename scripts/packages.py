"""Download and unpack programs. Used by the other scripts in this folder."""

import hashlib
import os
import platform
import shutil
import subprocess
import time
import zipfile
from pathlib import Path


def check_computer() -> None:
    if platform.system() != "Windows" or platform.machine().upper() != "AMD64":
        raise SystemExit("This script supports 64-bit Windows only for now.")


def install(name: str, url: str, checksum: str, folder: Path) -> None:
    if folder.exists():
        print(f"{name} is already in {folder}")
        return

    package = folder.with_name(f"{folder.name}.zip")
    if not package.exists() or sha256(package) != checksum:
        print(f"Downloading {name}", flush=True)
        if not download(url, package) or sha256(package) != checksum:
            package.unlink(missing_ok=True)
            raise SystemExit(f"{name} did not download correctly. Check your internet connection.")

    print(f"Unpacking {name}")
    unpacked = folder.with_name(f"{folder.name}-unpacking")
    shutil.rmtree(unpacked, ignore_errors=True)
    with zipfile.ZipFile(package) as archive:
        archive.extractall(unpacked)
    # Some packages hold a single folder, and others hold the files themselves.
    # Moving them last means that a folder with the final name is complete.
    contents = list(unpacked.iterdir())
    if len(contents) == 1 and contents[0].is_dir():
        move(contents[0], folder)
        unpacked.rmdir()
    else:
        move(unpacked, folder)
    package.unlink()


def download(url: str, file: Path) -> bool:
    """Download with the copy of curl that is part of Windows.

    It shows progress, tries again if the connection drops, and trusts the same
    websites as Windows does.
    """
    curl = Path(os.environ["SYSTEMROOT"]) / "System32" / "curl.exe"
    options = ["--fail", "--location", "--proto", "=https", "--retry", "3", "--progress-bar"]
    return subprocess.run([str(curl), *options, "--output", str(file), url]).returncode == 0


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
