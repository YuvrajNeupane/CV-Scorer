import re

import pytest
from fastapi.testclient import TestClient

from make_files import simple_pdf
from server import config
from server.main import app

LOCAL_URL = f"http://{config.HOST}:{config.PORT}"


@pytest.fixture
def client():
    return TestClient(app, base_url=LOCAL_URL)


def test_home_page_opens_the_panel(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.url.path == "/panel/"
    assert "not any employer's real ATS score" in response.text


def test_every_file_the_page_needs_is_served_from_here(client):
    page = client.get("/panel/").text
    files = re.findall(r'(?:src|href)="([^"]+)"', page)

    assert {"panel.js", "page.js", "panel.css"} <= set(files)
    for file in files:
        assert file == "data:," or client.get(f"/panel/{file}").status_code == 200


@pytest.mark.parametrize("path", ["/panel/", "/panel/panel.js"])
def test_browser_checks_for_an_updated_page(client, path):
    assert client.get(path).headers["Cache-Control"] == "no-cache"


def test_browser_neither_spell_checks_nor_saves_the_cv(client):
    boxes = re.findall(r"<textarea[^>]*>", client.get("/panel/").text)

    assert len(boxes) == 2
    for box in boxes:
        assert 'spellcheck="false"' in box and 'autocomplete="off"' in box


def test_page_contacts_no_other_website():
    for path in config.PANEL_PATH.iterdir():
        text = path.read_text(encoding="utf-8").replace(f"http://127.0.0.1:{config.PORT}", "")
        assert not re.search(r"https?://", text), path.name


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_page_may_use_the_server(host):
    origin = f"http://{host}:{config.PORT}"
    client = TestClient(app, base_url=origin)

    response = client.post("/extract", content=simple_pdf(), headers={"Origin": origin})

    assert response.status_code == 200


def test_only_panel_files_are_served(client):
    assert client.get("/panel/../server/config.py").status_code == 404
    assert client.get("/panel/%2e%2e/CLAUDE.md").status_code == 404
