import logging
import socket
import urllib.request
from pathlib import Path

import pytest

from server import config, grammar, processes
from server.bullets import join_lines
from server.grammar import languagetool

CVS = sorted((Path(__file__).parent / "fixtures" / "cvs").glob("*.txt"))

needs_languagetool = pytest.mark.skipif(
    not languagetool.is_installed(), reason="LanguageTool is not downloaded"
)

PLANTED = """Priya Neupane
😀 priya@example.com | linkedin.com/in/priyaneupane
Proffesional Experiance
Data Analyst, Northwind Exampleton Ltd Jul 2019 – Sep 2025
• Managment of weekly reports in PowerBI and Snowflake for the the sales team.
• I has worked with many client and recieved good feedback.
• Built color charts with kubectl
Skills
pandas, kubectl, comunication, NumPy, CCNA
"""


@needs_languagetool
def test_planted_mistakes_are_found_and_names_are_not():
    issues = grammar.check(PLANTED)

    assert [issue.text for issue in issues] == [
        "Proffesional",
        "Experiance",
        "Managment",
        "the the",
        "has",
        "many client",
        "recieved",
        "color",
        "comunication",
    ]
    assert issues[2].suggestions[0] == "Management"
    assert issues[2].line.startswith("• Managment of weekly reports")


@needs_languagetool
@pytest.mark.parametrize("path", CVS, ids=lambda path: path.stem)
def test_correct_cvs_have_no_false_alarms(path):
    assert grammar.check(path.read_text(encoding="utf-8")) == []


@needs_languagetool
def test_sentence_split_by_a_pdf_is_read_as_one():
    text = (
        "• Built weekly sales reports in Excel and Power BI for the regional\n"
        "managers and for the\n"
        "• Ran training for the new starters who joined the sales team in the\n"
        "the spring."
    )
    lines = join_lines(text)

    assert len(lines) == 2
    # The repeated word is on two different lines of the PDF.
    assert [(issue.text, issue.line) for issue in grammar.check(text)] == [("the the", lines[1])]


@needs_languagetool
def test_languagetool_cannot_be_reached_from_other_computers():
    port = languagetool.start()
    address = socket.gethostbyname(socket.gethostname())
    if address.startswith("127."):
        pytest.skip("this computer has no network address")

    with socket.socket() as sock:
        sock.settimeout(2)
        assert sock.connect_ex((address, port)) != 0


@needs_languagetool
def test_it_starts_again_after_a_crash():
    languagetool.start()
    languagetool._process.kill()
    languagetool._process.wait()

    assert languagetool.status() == "not running"
    assert grammar.check("I has a dog.")[0].text == "has"
    assert languagetool.status() == "running"


# --- Without the real program ----------------------------------------------


def test_missing_program_is_not_an_error(monkeypatch):
    monkeypatch.setattr(config, "JAVA_PATH", Path("does-not-exist"))
    monkeypatch.setattr(languagetool, "_port", None)

    assert languagetool.status() == "not installed"
    assert grammar.check("Some text") is None


def test_failed_check_does_not_log_the_text(monkeypatch, caplog):
    def fail(port, text, seconds, language):
        raise ValueError(f"Problem near {text}")

    monkeypatch.setattr(languagetool, "start", lambda: 1)
    monkeypatch.setattr(grammar, "_ask", fail)
    with caplog.at_level(logging.DEBUG, logger="server"):
        assert grammar.check("Morgan Example") is None

    assert "ValueError" in caplog.text
    assert "Morgan" not in caplog.text


def test_proxy_settings_are_ignored(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example.com")

    assert not any(
        isinstance(handler, urllib.request.ProxyHandler) and handler.proxies
        for handler in processes._opener.handlers
    )


@pytest.mark.parametrize(
    ("words", "mistakes", "expected"), [(400, 0, 100), (400, 4, 80), (50, 1, 90), (100, 50, 0)]
)
def test_score_depends_on_length(words, mistakes, expected):
    issue = grammar.Issue("teh", "", [], "")

    assert grammar.score("word " * words, [issue] * mistakes) == expected
