import json

import pytest
from fastapi.testclient import TestClient

from server import config, processes, rewrite
from server.main import app
from server.rewrite import find_problem, improve

WEAK = "Responsible for making Power BI reports."
GOOD = "Built Power BI reports for [team], reducing [task] by [add your number]."


@pytest.fixture
def answers(monkeypatch):
    """Replace the language model with a list of answers, and record what it is asked."""
    waiting, asked = [], []

    def fake(messages):
        asked.append([message["content"] for message in messages])
        return waiting.pop(0)

    monkeypatch.setattr(rewrite, "_ask_model", fake)
    waiting_and_asked = type("Answers", (), {"next": waiting, "asked": asked})
    return waiting_and_asked


# --- The safety check ------------------------------------------------------


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (WEAK, GOOD),
        ("Helped with stock checks", "Supported stock checks using [tool]"),
        ("Was organising weekly rotas for staff", "Organised weekly rotas for staff"),
        ("Did filing and answered phones", "Answered phones and completed filing"),
        ("Cut costs by £1,200", "Cut costs by £1,200 through [task]"),
        ("Duties included booking meeting rooms", "Performed booking of rooms for meetings"),
        ("In charge of ordering supplies", "Ordered supplies using [tool]"),
        ("Led a team of 6", "Led a team of 6, increasing [task] by [add your number]"),
    ],
)
def test_honest_rewrites_are_accepted(old, new):
    assert find_problem(old, new) is None


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        (WEAK, "Built 12 Power BI reports", "12"),
        (WEAK, "Built twelve Power BI reports", "twelve"),
        (WEAK, "Built Power BI reports, reducing [task] by 30%", "30%"),
        (WEAK, "Built Power BI reports, reducing [task] by [30%]", "[30%]"),
        (WEAK, "Built Power BI and Tableau reports", "Tableau"),
        (WEAK, "Built Power BI reports with SQL", "SQL"),
        (WEAK, "Built Power BI reports at Google", "google"),
        (WEAK, "Built Power BI reports for senior managers", "senior"),
        (WEAK, "Built Power BI reports, improving reports", "improving"),
        (WEAK, "Built insightful Power BI reports", "insightful"),
        (WEAK, "Built Power BI reports and processes", "processes"),
        (WEAK, "Led Power BI reports", "led"),
        (WEAK, "Managed Power BI reports", "managed"),
        (WEAK, "Built reports for [team]", "Power BI is missing"),
        ("Helped with making reports", "Built reports", "helped"),
        ("Served 40 customers a day", "Served customers each day", "40 is missing"),
        ("Worked at Example Foods on tills", "Handled tills", "Example is missing"),
        ("Completed audits without errors", "Completed audits with errors", "without"),
        ("Filed letters, booked rooms and ordered paper", "Filed letters", "Too much"),
        (WEAK, "", "no bullet"),
        ("Raised £500", "Raised £5000", "£5000"),
        ("Ran 2 shops", "Ran 2 shops and one cafe", "one"),
    ],
)
def test_invented_or_lost_facts_are_refused(old, new, reason):
    assert reason in find_problem(old, new)


# --- Choosing a suggestion -------------------------------------------------


def test_better_version_is_returned_with_both_scores(answers):
    answers.next.append(GOOD)
    result = improve(WEAK)

    assert (result.old_text, result.new_text) == (WEAK, GOOD)
    assert result.new_score > result.old_score
    assert "[brackets]" in result.message


def test_refused_answer_is_retried_with_the_reason(answers):
    answers.next.extend(["Built 12 Power BI reports", GOOD])

    assert improve(WEAK).new_text == GOOD
    assert "The number 12 is not in the original" in answers.asked[1][-1]


def test_it_gives_up_after_one_retry(answers):
    answers.next.extend(["Built 12 Power BI reports", "Led Power BI reports", GOOD])
    result = improve(WEAK)

    assert (result.new_text, result.new_score) == (None, None)
    assert result.message == "No better version was found."
    assert answers.next == [GOOD]


def test_version_that_does_not_score_higher_is_not_shown(answers):
    answers.next.extend(["Made Power BI reports"] * 2)
    old = "Produced Power BI reports for the sales team"

    assert improve(old).new_text is None


def test_strong_bullet_is_left_alone(answers):
    text = "Cut report preparation time by 40% by automating the monthly data checks."

    assert improve(text).new_text is None
    assert answers.asked == []


def test_job_description_is_never_shown_to_the_model(answers):
    answers.next.append(GOOD)
    improve(WEAK, "Contoso needs Power BI, Tableau and SQL. Salary £50,000.")
    asked = " ".join(answers.asked[0])

    assert "Put these near the start: Power BI" in asked
    for word in ("Contoso", "Tableau", "SQL", "50,000"):
        assert word not in asked


# --- Without Ollama, and the /rewrite route --------------------------------


@pytest.fixture
def client():
    return TestClient(app, base_url=f"http://{config.HOST}:{config.PORT}")


def test_missing_model_gives_a_clear_message(client, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "OLLAMA_DATA_PATH", tmp_path)
    response = client.post("/rewrite", json={"bullet": WEAK})

    assert rewrite.status() == "not installed"
    assert response.status_code == 503
    assert "download_ollama.py" in response.json()["detail"]


def test_failure_does_not_log_the_bullet(monkeypatch, caplog):
    def fail(port, path, data, seconds):
        raise OSError(f"Problem near {json.loads(data)['messages']}")

    monkeypatch.setattr(rewrite, "status", lambda: "running")
    monkeypatch.setattr(rewrite.ollama, "start", lambda: 1)
    monkeypatch.setattr(processes, "ask", fail)
    with pytest.raises(rewrite.Unavailable) as caught:
        improve(WEAK)

    assert "OSError" in caplog.text
    assert "Power BI" not in caplog.text + str(caught.value)


def test_ollama_runs_privately(monkeypatch):
    monkeypatch.setenv("OLLAMA_DEBUG", "1")
    monkeypatch.setenv("OLLAMA_HOST", "0.0.0.0")
    environment = rewrite._command(1234).environment

    assert environment["OLLAMA_HOST"] == "127.0.0.1:1234"
    assert environment["OLLAMA_NO_CLOUD"] == "1"
    assert "OLLAMA_DEBUG" not in environment


def test_route_returns_the_suggestion(client, answers):
    answers.next.append(GOOD)
    response = client.post("/rewrite", json={"bullet": WEAK})

    assert response.status_code == 200
    assert response.json()["new_text"] == GOOD


def test_route_refuses_long_text_and_other_websites(client):
    assert client.post("/rewrite", json={"bullet": "x" * 1001}).status_code == 413
    refused = client.post(
        "/rewrite", json={"bullet": WEAK}, headers={"Origin": "https://example.com"}
    )
    assert refused.status_code == 403
