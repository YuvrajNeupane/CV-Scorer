from pathlib import Path
from time import perf_counter

import pytest
from fastapi.testclient import TestClient

from make_files import simple_docx, simple_pdf
from server import config
from server.detect import detect
from server.extract import extract
from server.main import app

FIXTURES = Path(__file__).parent / "fixtures"
CVS = sorted((FIXTURES / "cvs").glob("*.txt"))
OTHERS = sorted((FIXTURES / "other").glob("*.txt"))

# CVs the current rules do not recognise. Remove a name here if that changes.
KNOWN_MISSES = {"no_contact", "unusual_headings"}


def read(path):
    return path.read_text(encoding="utf-8")


def signals(text):
    return {signal.name: signal for signal in detect(text).signals}


@pytest.mark.parametrize("path", CVS, ids=lambda path: path.stem)
def test_cvs_are_recognised(path):
    assert detect(read(path)).is_cv == (path.stem not in KNOWN_MISSES)


@pytest.mark.parametrize("path", OTHERS, ids=lambda path: path.stem)
def test_other_documents_are_not_cvs(path):
    assert not detect(read(path)).is_cv


def test_pdf_and_word_versions_get_the_same_result():
    assert detect(extract(simple_pdf()).text) == detect(extract(simple_docx()).text)


def test_confidence_is_the_share_of_points():
    result = detect(read(FIXTURES / "cvs" / "data_analyst.txt"))

    assert (result.points, result.confidence) == (10, 1.0)


@pytest.mark.parametrize("text", ["", "   \n\n", "•"])
def test_empty_text_is_not_a_cv(text):
    result = detect(text)

    assert (result.is_cv, result.confidence, result.signals) == (False, 0, [])


def test_points_without_two_headings_are_not_enough():
    text = read(FIXTURES / "cvs" / "data_analyst.txt")
    for heading in ("Summary\n", "Education\n", "Skills\n"):
        text = text.replace(heading, "")

    assert not detect(text).is_cv


@pytest.mark.parametrize(
    "line",
    ["Experience", "WORK EXPERIENCE:", "• Employment History", "E X P E R I E N C E", "Career history"],
)
def test_heading_styles(line):
    assert signals(line)["headings"].found == ["Experience"]


@pytest.mark.parametrize(
    "line", ["I have experience in sales", "Experience of working with people is needed", "Background"]
)
def test_sentences_are_not_headings(line):
    assert "headings" not in signals(line)


@pytest.mark.parametrize(
    "dates",
    [
        "Jul 2019 – Sep 2025",
        "07/2019 - Present",
        "2019–2021",
        "June 2016 to April 2020",
        "Mar – Sep 2020",
        "1 March 2019 until 3 May 2020",
        "Sept. 2020 -\nnow",
    ],
)
def test_date_styles(dates):
    assert signals(f"{dates}\nExample\n{dates}")["date ranges"].points == 2


@pytest.mark.parametrize("text", ["2025-10-03 and 2025-11-04", "18:00 – 19:30, 9:00 – 10:00", "In 2019 and 2020"])
def test_other_dates_are_not_ranges(text):
    assert "date ranges" not in signals(text)


@pytest.mark.parametrize("number", ["07700 900123", "+44 7700 900789", "(555) 010-0199", "01632 960001"])
def test_phone_styles(number):
    assert signals(f"Tel: {number}")["contact details near the top"].found == ["phone"]


def test_contact_details_far_down_do_not_count():
    assert signals("A line of text\n" * 20 + "morgan@example.com") == {}


def test_company_page_is_not_a_personal_profile():
    assert "profile link" not in signals("linkedin.com/company/example")
    assert "profile link" in signals("linkedin.com/in/morgan-example")
    assert "profile link" in signals("LinkedIn | GitHub")


def test_many_dates_on_one_line_are_quick():
    start = perf_counter()
    detect("Jul 2019 – " * 10_000)

    assert perf_counter() - start < 5  # it took minutes when lines were searched repeatedly


# --- The /detect route -----------------------------------------------------


@pytest.fixture
def client():
    return TestClient(app, base_url=f"http://{config.HOST}:{config.PORT}")


def test_route_returns_the_result(client):
    response = client.post("/detect", json={"text": read(FIXTURES / "cvs" / "it_support.txt")})

    assert response.status_code == 200
    body = response.json()
    assert body["is_cv"] is True
    assert body["confidence"] == 0.9
    assert body["signals"][0]["name"] == "headings"
    assert "sam.placeholder@example.com" not in response.text


@pytest.mark.parametrize("content", [b"Morgan Example", b'{"cv": "Morgan Example"}', b'{"text": 5}'])
def test_route_does_not_repeat_what_it_could_not_read(client, content):
    response = client.post("/detect", content=content)

    assert response.status_code == 422
    assert "Morgan" not in response.text


def test_route_refuses_long_text_and_other_websites(client):
    long_text = {"text": "x" * config.MAX_TEXT_BYTES}

    assert client.post("/detect", json=long_text).status_code == 413
    refused = client.post("/detect", json={"text": "x"}, headers={"Origin": "https://example.com"})
    assert refused.status_code == 403
