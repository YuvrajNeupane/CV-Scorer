"""Set up the Word add-in for your Windows account, or remove it.

    python scripts/setup_word.py            set up, or renew the certificate
    python scripts/setup_word.py --remove   undo everything this script did

Word only opens add-ins from a secure address. Microsoft's certificate tool
makes a certificate for this computer, and Windows asks you to trust it.
"""

import shutil
import subprocess
import sys
import winreg
import xml.etree.ElementTree as ElementTree
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "word-addin" / "manifest.xml"
TOOL = ROOT / "tools" / "dev-certs"
# Exact versions, because older ones sent usage data to Microsoft.
PACKAGES = ("office-addin-dev-certs@3.0.1", "office-addin-usage-data@3.0.1")
CERTIFICATE_DAYS = 365

# Where Word looks for add-ins that do not come from its store.
REGISTRY_KEY = r"SOFTWARE\Microsoft\Office\16.0\WEF\Developer"


def certificate_tool(*arguments: str) -> None:
    script = TOOL / "node_modules" / "office-addin-dev-certs" / "cli.js"
    if not script.exists():
        npm, node = shutil.which("npm"), shutil.which("node")
        if not npm or not node:
            raise SystemExit("This needs Node.js. Install it from https://nodejs.org, then try again.")
        print("Downloading Microsoft's certificate tool")
        TOOL.mkdir(parents=True, exist_ok=True)
        options = ["--ignore-scripts", "--no-audit", "--no-fund", "--prefix", str(TOOL)]
        subprocess.run([npm, "install", *options, *PACKAGES], check=True)
    subprocess.run([shutil.which("node"), str(script), *arguments], check=True)


def addin_id() -> str:
    return ElementTree.parse(MANIFEST).getroot().findtext("{*}Id")


def set_up() -> None:
    print("If Windows asks whether to trust a certificate for Office Add-ins, select Yes.")
    certificate_tool("install", "--days", str(CERTIFICATE_DAYS))
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY) as key:
        winreg.SetValueEx(key, addin_id(), 0, winreg.REG_SZ, str(MANIFEST))
    print("Done. Restart the CV Scorer server and Word, then select CV Scorer on the Home tab.")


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
