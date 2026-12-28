"""Checks that this repository is safe and complete to publish."""

import json
import re
import struct
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


def tracked_files():
    """Files that Git holds or would add. There is no Git in a ZIP download."""
    try:
        command = ["git", "ls-files", "--cached", "--others", "--exclude-standard"]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("This is not a Git repository")
    return [ROOT / name for name in result.stdout.splitlines() if (ROOT / name).is_file()]


def texts():
    for path in tracked_files():
        if path.suffix != ".png":
            yield path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8")


EMAIL = re.compile(r"[\w.+-]+@([a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,})\b", re.I)
INVENTED_EMAIL = re.compile(r"(?:.+\.)?example(?:\.(?:com|org|net|co\.uk))?|.+\.(?:example|test|invalid)", re.I)
# Ofcom keeps 07700 900000 to 900999 for use in stories.
MOBILE = re.compile(r"(?<!\d)(?:\+44\s?\(?0?\)?\s?|0)7\d{3}[\s-]?\d{3}[\s-]?\d{3}(?!\d)")
INVENTED_MOBILE = re.compile(r"7700[\s-]?900")
SECRETS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY|\bgh[pousr]_\w{30}|\bgithub_pat_\w{30}|\bAKIA[0-9A-Z]{16}\b|"
    r"\bhf_[A-Za-z]{30}|\bsk-[\w-]{30}"
)
HOME_FOLDER = re.compile(r"[A-Z]:[\\/]+Users[\\/]+(?!you\b|name\b)\w+", re.I)


def find_private_details(text):
    return [
        *(m[0] for m in EMAIL.finditer(text) if not INVENTED_EMAIL.fullmatch(m[1])),
        *(m[0] for m in MOBILE.finditer(text) if not INVENTED_MOBILE.search(m[0])),
        *(m[0] for m in SECRETS.finditer(text)),
        *(m[0] for m in HOME_FOLDER.finditer(text)),
    ]


def test_no_private_details():
    # The licences of the libraries name their authors, and must stay as they are.
    own = [(name, text) for name, text in texts() if not name.endswith("/licences.md")]
    found = {name: details for name, text in own if (details := find_private_details(text))}

    assert found == {}


@pytest.mark.parametrize(
    "text",
    [
        "someone@" + "mail.com",
        "07911 " + "123456",
        "+44 7911 " + "123 456",
        "-----BEGIN " + "RSA PRIVATE KEY-----",
        "ghp_" + "a1B2" * 9,
        "C:\\Users\\" + "someone\\cv.docx",
    ],
)
def test_private_details_are_noticed(text):
    assert find_private_details(f"My details: {text}.")


def test_only_expected_kinds_of_files():
    for path in tracked_files():
        name = path.relative_to(ROOT)
        assert name.parts[0] not in ("private", "tools", "models", ".venv")
        assert path.suffix.lower() not in (".pdf", ".doc", ".docx", ".pem", ".key", ".crt", ".pfx", ".log")
        assert path.stat().st_size < 1_000_000


def test_pictures_hold_no_hidden_details():
    for path in tracked_files():
        if path.suffix != ".png":
            continue
        data, position, parts = path.read_bytes(), 8, set()
        while position < len(data):
            (size,) = struct.unpack(">I", data[position : position + 4])
            parts.add(data[position + 4 : position + 8])
            position += size + 12
        assert parts <= {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}, path.name


@pytest.mark.parametrize("name", ["README.md", "THIRD-PARTY-LICENCES.md"])
def test_links_inside_the_project_work(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    for link in re.findall(r"\]\(([^)]+)\)", text) + re.findall(r'src="([^"]+)"', text):
        if link.startswith("https://"):
            continue
        file, _, heading = link.partition("#")
        page = ROOT / (file or name)
        assert page.exists(), link
        if heading:
            headings = re.findall(r"^#+ (.+)$", page.read_text(encoding="utf-8"), re.M)
            assert heading in [re.sub(r"[^\w -]", "", h).lower().replace(" ", "-") for h in headings]


def test_licence_page_lists_every_library():
    page = (ROOT / "THIRD-PARTY-LICENCES.md").read_text(encoding="utf-8")
    for line in (ROOT / "requirements-lock.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            name, version = line.split("==")
            assert f"[{name}](https://pypi.org/project/{name}/{version}/) | {version} |" in page


def test_chrome_and_word_have_the_same_version():
    chrome = json.loads((ROOT / "chrome-extension" / "manifest.json").read_text(encoding="utf-8"))["version"]
    word = (ROOT / "word-addin" / "manifest.xml").read_text(encoding="utf-8")
    # Word wants four parts, Chrome takes three.
    assert f"<Version>{chrome}.0</Version>" in word
