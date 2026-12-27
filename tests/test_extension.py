import base64
import hashlib
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import config
from server.main import app

ROOT = Path(__file__).parent.parent
EXTENSION = ROOT / "chrome-extension"
SERVER = f"http://127.0.0.1:{config.PORT}"


@pytest.fixture
def client():
    return TestClient(app, base_url=SERVER)


@pytest.fixture
def manifest():
    return json.loads((EXTENSION / "manifest.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["index.html", "panel.css", "panel.js"])
def test_panel_copies_are_up_to_date(name):
    same = (EXTENSION / name).read_bytes() == (ROOT / "panel" / name).read_bytes()
    assert same, "Run: python scripts/copy_panel.py"


def test_permissions_stay_small(manifest):
    assert manifest["permissions"] == ["activeTab", "scripting", "sidePanel"]
    assert manifest["host_permissions"] == [f"{SERVER}/*", "file:///*"]
    assert not {"content_scripts", "externally_connectable", "optional_host_permissions"} & set(manifest)


def test_every_file_in_the_manifest_exists(manifest):
    for name in [manifest["background"]["service_worker"], *manifest["icons"].values()]:
        assert (EXTENSION / name).is_file()


def test_server_allows_the_id_that_the_key_gives(manifest):
    digest = hashlib.sha256(base64.b64decode(manifest["key"])).hexdigest()[:32]
    assert "".join(chr(ord("a") + int(digit, 16)) for digit in digest) == config.EXTENSION_ID


def test_only_this_extension_may_use_the_server(client):
    def status(origin):
        return client.post("/detect", json={"text": "Hello"}, headers={"Origin": origin}).status_code

    assert status(f"chrome-extension://{config.EXTENSION_ID}") == 200
    assert status(f"chrome-extension://{'a' * 32}") == 403
    assert status(f"https://{config.EXTENSION_ID}") == 403


def test_extension_contacts_only_the_local_server():
    for path in EXTENSION.glob("*.*"):
        text = path.read_text(encoding="utf-8").replace(SERVER, "")
        assert not re.search(r"https?://", text), path.name


def test_extension_stores_nothing():
    for path in EXTENSION.glob("*.js"):
        assert not re.search(r"storage|indexedDB|console\.", path.read_text(encoding="utf-8")), path.name
