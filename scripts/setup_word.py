"""Set up the Word add-in for your Windows account, or remove it.

    python scripts/setup_word.py                   set up, or renew the certificate
    python scripts/setup_word.py --shared-folder   let Word install it from a shared folder
    python scripts/setup_word.py --remove          undo everything this script did

Word only opens add-ins from a secure address. Microsoft's certificate tool
makes a certificate for this computer, and Windows asks you to trust it.

With --shared-folder, the word-addin folder is shared on this computer, only
with you, and Word lists the add-in under SHARED FOLDER. Windows asks for
permission first. The firewall is left as it was, so that other computers on
the network still cannot open the folder.
"""

import base64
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

# The shared folder, and where Word keeps the list of shared folders to trust.
SHARE = "CVScorer"
SHARE_URL = rf"\\localhost\{SHARE}"
SHARES_KEY = r"SYSTEM\CurrentControlSet\Services\LanmanServer\Shares"
CATALOG_ID = "{2f0c1c0e-6c1b-4a4e-9a3f-0d5b7f1e8c42}"
CATALOGS_KEY = r"SOFTWARE\Microsoft\Office\16.0\WEF\TrustedCatalogs"
SHOW_IN_MENU = 1

# Windows opens the firewall for file sharing when a folder is shared. Nobody
# else needs this folder, so close whatever was closed before.
SHARE_SCRIPT = """
$ErrorActionPreference = 'Stop'
$open = { Get-NetFirewallRule -Name 'FPS*' | Where-Object Enabled -eq 'True' }
$before = @(& $open | ForEach-Object Name)
if (Get-SmbShare -Name $name -ErrorAction SilentlyContinue) { Remove-SmbShare -Name $name -Force }
try {
    New-SmbShare -Name $name -Path $path -ChangeAccess $user -Description 'CV Scorer add-in for Word'
} finally {
    & $open | Where-Object Name -notin $before | Disable-NetFirewallRule
}
"""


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


def run_as_administrator(script: str, **values: str) -> bool:
    """Run PowerShell after Windows asks the user for permission."""
    quoted = {name: value.replace("'", "''") for name, value in values.items()}
    lines = [f"${name} = '{value}'" for name, value in quoted.items()]
    code = base64.b64encode("\n".join([*lines, script]).encode("utf-16-le")).decode()
    start = (
        "try { $p = Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -PassThru "
        f"-ArgumentList '-NoProfile -EncodedCommand {code}'; exit $p.ExitCode }} catch {{ exit 1 }}"
    )
    return subprocess.run(["powershell", "-NoProfile", "-Command", start]).returncode == 0


def shared_path() -> str | None:
    """Return the folder that is shared for Word, if there is one."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, SHARES_KEY) as key:
            details, _ = winreg.QueryValueEx(key, SHARE)
    except FileNotFoundError:
        return None
    return next(item.removeprefix("Path=") for item in details if item.startswith("Path="))


def has_catalog() -> bool:
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{CATALOGS_KEY}\{CATALOG_ID}"))
        return True
    except FileNotFoundError:
        return False


def use_shared_folder() -> None:
    folder = str(MANIFEST.parent)
    if shared_path() != folder:
        print("Windows asks for permission to share the word-addin folder with you. Select Yes.", flush=True)
        user = rf"{os.environ['USERDOMAIN']}\{os.environ['USERNAME']}"
        if not run_as_administrator(SHARE_SCRIPT, name=SHARE, path=folder, user=user):
            raise SystemExit("The folder was not shared, so nothing was changed in Word.")
    if not os.path.isfile(rf"{SHARE_URL}\{MANIFEST.name}"):
        raise SystemExit(f"Windows cannot open {SHARE_URL}, so nothing was changed in Word.")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{CATALOGS_KEY}\{CATALOG_ID}") as key:
        winreg.SetValueEx(key, "Id", 0, winreg.REG_SZ, CATALOG_ID)
        winreg.SetValueEx(key, "Url", 0, winreg.REG_SZ, SHARE_URL)
        winreg.SetValueEx(key, "Flags", 0, winreg.REG_DWORD, SHOW_IN_MENU)
    forget_developer_copy()  # or Word would have the same add-in twice
    print("Done. Close every Word window and open Word again. Then, once only:")
    print("  Home > Add-ins > More Add-ins (or Advanced) > SHARED FOLDER > CV Scorer > Add")


def forget_developer_copy() -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, addin_id())
    except FileNotFoundError:
        pass  # it was not set up


def set_up() -> None:
    print("If Windows asks whether to trust a certificate for Office Add-ins, select Yes.")
    certificate_tool("install", "--days", str(CERTIFICATE_DAYS))
    if has_catalog():
        print("Done. Restart CV Scorer and Word. Word keeps using the shared folder.")
        return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGISTRY_KEY) as key:
        winreg.SetValueEx(key, addin_id(), 0, winreg.REG_SZ, str(MANIFEST))
    print("Done. Restart CV Scorer and Word, then select CV Scorer on the Home tab.")


def remove() -> None:
    forget_developer_copy()
    if has_catalog():
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"{CATALOGS_KEY}\{CATALOG_ID}")
    if shared_path():
        print("Windows asks for permission to stop sharing the word-addin folder. Select Yes.", flush=True)
        if not run_as_administrator("Remove-SmbShare -Name $name -Force -ErrorAction Stop", name=SHARE):
            print("The folder is still shared. Run this again, and select Yes.")
    print("If Windows asks whether to delete the certificate, select Yes.")
    certificate_tool("uninstall")
    print("Done. The add-in disappears when you restart Word.")


if __name__ == "__main__":
    try:
        if "--remove" in sys.argv[1:]:
            remove()
        elif "--shared-folder" in sys.argv[1:]:
            use_shared_folder()
        else:
            set_up()
    except subprocess.CalledProcessError:
        raise SystemExit("The certificate tool did not finish, so the setup is not complete.") from None
