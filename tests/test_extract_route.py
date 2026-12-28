import tempfile

import pytest
from fastapi.testclient import TestClient

from make_files import CV_LINES, simple_docx, simple_pdf
from server import config
from server.main import app


@pytest.fixture
def client():
    return TestClient(app, base_url=f"http://{config.HOST}:{config.PORT}")


@pytest.mark.parametrize("make_file", [simple_pdf, simple_docx])
def test_file_is_returned_as_text(client, make_file):
    response = client.post("/extract", content=make_file())

    assert response.status_code == 200
    answer = response.json()
    assert [line for line in answer["text"].splitlines() if line] == CV_LINES
    assert answer["warnings"] == []


def test_unreadable_file_gets_a_clear_message(client):
    response = client.post("/extract", content=b"just some text")

    assert response.status_code == 415
    assert response.json() == {"detail": "This is not a PDF or a Word (.docx) file."}


def test_file_over_the_limit_is_refused(client):
    response = client.post("/extract", content=b"x" * (config.MAX_UPLOAD_BYTES + 1))

    assert response.status_code == 413
    assert "10 MB" in response.json()["detail"]


@pytest.mark.parametrize("origin", ["https://example.com", "null", "http://127.0.0.1:9999"])
def test_other_websites_are_refused(client, origin):
    response = client.post("/extract", content=simple_pdf(), headers={"Origin": origin})

    assert response.status_code == 403
    assert "Morgan" not in response.text


def test_large_file_is_never_written_to_disk(client, monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("a temporary file was created")

    for name in ("TemporaryFile", "NamedTemporaryFile", "SpooledTemporaryFile", "mkstemp"):
        monkeypatch.setattr(tempfile, name, fail)
    monkeypatch.setattr("starlette.formparsers.SpooledTemporaryFile", fail)
    large_pdf = simple_pdf() + b"\n%" + b" " * (3 * 1024 * 1024)

    response = client.post("/extract", content=large_pdf)

    assert response.status_code == 200
    assert "Morgan Example" in response.json()["text"]
