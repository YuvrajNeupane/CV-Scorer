import csv
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import config, history
from server.main import app

CHECK = {"cv": "cv.docx", "profile": "Data Analyst", "country": "Ireland", "job": "", "cv_score": 82, "job_score": None}
ROOT = Path(__file__).parent.parent


@pytest.fixture
def client():
    return TestClient(app, base_url=f"http://{config.HOST}:{config.PORT}")


def save(client, **changes):
    response = client.post("/history", json=CHECK | changes)
    assert response.status_code == 200
    return response.json()["checks"]


def rows():
    with config.HISTORY_PATH.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.reader(file))


def test_each_new_score_is_kept_in_order(client):
    save(client)
    save(client, cv_score=88)
    checks = save(client, cv_score=88, job="Chef, Zürich", job_score=40, country="Switzerland")

    assert [(c["cv_score"], c["job_score"], c["country"]) for c in checks] == [
        (82, None, "Ireland"), (88, None, "Ireland"), (88, 40, "Switzerland")]  # fmt: skip
    assert checks[-1]["job"] == "Chef, Zürich"
    assert datetime.now() - datetime.fromisoformat(checks[-1]["at"]) < timedelta(minutes=1)
    assert rows()[0] == history.HEADINGS and len(rows()) == 4
    assert config.HISTORY_PATH.read_bytes().count(b"\xef\xbb\xbf") == 1  # only at the start, for Excel


def test_same_score_again_is_one_check_until_later(client, monkeypatch):
    save(client)
    assert len(save(client)) == 1

    monkeypatch.setattr(config, "SAME_CHECK_MINUTES", 0)
    assert len(save(client)) == 2


def test_cv_text_cannot_be_saved(client):
    response = client.post("/history", json=CHECK | {"cv_text": "Morgan Example"})

    assert response.status_code == 422 and "Morgan" not in response.text
    assert client.post("/history", json=CHECK | {"job": "x" * 201}).status_code == 413
    assert not config.HISTORY_PATH.exists()


def test_panel_sends_no_text_of_the_cv_or_the_job():
    source = (ROOT / "panel-src" / "src" / "App.tsx").read_text(encoding="utf-8")
    sent = re.search(r"const check = {(.*?)\n    }", source, re.S)[1]

    assert re.findall(r"(\w+):", sent)[0] == "cv" and "cv.name" in sent
    assert not re.search(r"cv\.text|scores\.job|\bbullets\b", sent)


def test_name_cannot_become_a_formula_or_a_new_line(client):
    save(client, job='=HYPERLINK("http://x")\n@SUM(1)', job_score=1)

    assert rows()[1][4] == 'HYPERLINK("http://x") @SUM(1)'


def test_line_that_was_changed_by_hand_is_left_out(client):
    save(client)
    with config.HISTORY_PATH.open("a", encoding="utf-8") as file:
        file.write("my note\n02/01/2027,cv,Chef,,,80,\n2027-01-02 14:05,cv,Chef,,,80,\n")

    assert [check["profile"] for check in save(client, cv_score=90)] == ["Data Analyst", "Chef", "Data Analyst"]


def test_file_that_is_in_use_gives_a_clear_message(client, monkeypatch):
    def locked(*args, **options):
        raise PermissionError

    monkeypatch.setattr(Path, "open", locked)
    response = client.post("/history", json=CHECK)

    assert response.status_code == 503
    assert "close it" in response.json()["detail"]


def test_other_websites_cannot_add_or_read_scores(client):
    assert client.post("/history", json=CHECK, headers={"Origin": "https://example.com"}).status_code == 403
    assert client.get("/history").status_code == 405


def test_git_ignores_the_history():
    assert "/history/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
