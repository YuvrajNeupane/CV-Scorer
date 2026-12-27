"""Set up the Word add-in for your Windows account, or remove it.

    python scripts/setup_word.py            set up, or renew the certificate
    python scripts/setup_word.py --remove   undo everything this script did

Word only opens add-ins from a secure address. Microsoft's certificate tool
makes a certificate for this computer, and Windows asks you to trust it.
"""

import os
import shutil
import subprocess
import sys
import winreg
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from packages import install

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "word-addin" / "manifest.xml"
TOOL = ROOT / "tools" / "dev-certs"
# Exact versions, because older ones sent usage data to Microsoft.
PACKAGES = ("office-addin-dev-certs@3.0.1", "office-addin-usage-data@3.0.1")
CERTIFICATE_DAYS = 365

# The tool needs Node.js. This copy is only downloaded if it is not installed.
NODE = ROOT / "tools" / "node"
NODE_URL = "https://nodejs.org/dist/v26.15.1/node-v26.15.1-win-x64.zip"
NODE_SHA256 = "d2547f11d5f9b9d227c73ae32ce7c47ea9acfdf1fe77421268909c5e0c37de1e"

# Where Word looks for add-ins that do not come from its store.
REGISTRY_KEY = r"SOFTWARE\Microsoft\Office\16.0\WEF\Developer"


def certificate_tool(*arguments: str) -> None:
    script = TOOL / "node_modules" / "office-addin-dev-certs" / "cli.js"
    if not script.exists():
        npm = find("npm")
        print("Downloading Microsoft's certificate tool", flush=True)
        TOOL.mkdir(parents=True, exist_ok=True)
        options = ["--ignore-scripts", "--no-audit", "--no-fund", "--prefix", str(TOOL)]
        if subprocess.run([npm, "install", *options, *PACKAGES]).returncode:
            raise SystemExit("The certificate tool did not download. Check your internet connection.")
    if subprocess.run([find("node"), str(script), *arguments]).returncode:
        raise SystemExit("The certificate was not changed. Run this again, and select Yes if asked.")


def find(program: str) -> str:
    """Return the path to node or npm, from a private copy if Node.js is not installed."""
    if not (shutil.which("node") and shutil.which("npm")):
        NODE.parent.mkdir(exist_ok=True)
        install("Node.js (41 MB)", NODE_URL, NODE_SHA256, NODE)
        os.environ["PATH"] = f"{NODE}{os.pathsep}{os.environ['PATH']}"
    return shutil.which(program)


def addin_id() -> str:
    return ElementTree.parse(MANIFEST).getroot().findtext("{*}Id")


def set_up() -> None:
    print("If Windows asks whether to trust a certificate for Office Add-ins, select Yes.")
    certificate_tool("install", "--days", str(CERTIFICATE_DAYS))
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY) as key:
        winreg.SetValueEx(key, addin_id(), 0, winreg.REG_SZ, str(MANIFEST))
    print("Done. Restart CV Scorer and Word, then select CV Scorer on the Home tab.")


def remove() -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, addin_id())
    except FileNotFoundError:
        pass  # it was not set up
    print("If Windows asks whether to delete the certificate, select Yes.")
    certificate_tool("uninstall")
    print("Done. The add-in disappears when you restart Word.")


if __name__ == "__main__":
    try:
        remove() if "--remove" in sys.argv[1:] else set_up()
    except subprocess.CalledProcessError:
        raise SystemExit("The certificate tool did not finish, so the setup is not complete.") from None
