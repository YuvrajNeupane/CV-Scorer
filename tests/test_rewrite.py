import json

import pytest
from fastapi.testclient import TestClient

from server import config, processes, rewrite
from server.main import app
from server.rewrite import find_problem, improve

WEAK = "Responsible for making Power BI reports."
GOOD = "Built Power BI reports for [team], reducing [task] by [X%]."


@pytest.fixture
def answers(monkeypatch):
    """Replace the language model with a list of answers, and record what it is asked."""
    waiting, asked = [], []

    def fake(messages, seed):
        asked.append([message["content"] for message in messages])
        return waiting.pop(0)

    monkeypatch.setattr(rewrite, "_ask_model", fake)
    waiting_and_asked = type("Answers", (), {"next": waiting, "asked": asked})
    return waiting_and_asked


# --- The safety check ------------------------------------------------------


def test_a_skill_is_only_lost_if_its_words_are():
    assert find_problem("Responsible for managing budgets in Excel", "Managed budgets in Excel for [team]") is None
    assert "missing" in find_problem("Responsible for managing budgets in Excel", "Managed budgets for [team]")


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
        ("Led a team of 6", "Led a team of 6, increasing [task] by [X%]"),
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


def test_best_of_three_candidates_is_shown(answers):
    old = "Responsible for training 12 new starters"
    best = "Trained 12 new starters, increasing [task] by [X%]"
    answers.next.extend(["Supported training of 12 new starters", "Completed training", best])

    result = improve(old)
    assert (result.new_text, result.new_score) == (best, 9)
    assert result.missing == ["Is 10 to 28 words long"]


def test_it_stops_when_no_other_version_could_score_more(answers):
    """Without a real number the most is 8, and the first of equal versions wins."""
    answers.next.extend([LONG_GOOD, "never asked for"])
    result = improve(LONG)

    assert (result.new_text, result.new_score) == (LONG_GOOD, 8)
    assert answers.next == ["never asked for"]


LONG = (
    "Having experience in developing web pages using HTML5, CSS3, TypeScript and Angular, "
    "with responsive layouts for customer portals."
)
LONG_GOOD = (
    "Developed web pages with responsive layouts for customer portals using HTML5, CSS3, "
    "TypeScript and Angular, reducing [task] by [X%]."
)


@pytest.mark.parametrize(
    ("old", "expected"),
    [
        (LONG, "Developed web pages using HTML5, CSS3, TypeScript and Angular"),
        ("Hands-on experience with Spring Boot and Hibernate for secure banking services", "Applied Spring Boot"),
        ("Experience managing Oracle and MySQL databases, including triggers and procedures", "Managed Oracle"),
        ("Gained experience in continuous integration using Jenkins, Maven, Docker and Git", "Applied continuous"),
        ("Good knowledge of Docker, Kubernetes and Jenkins for deployment", "Applied knowledge of Docker"),
        ("Experience in writing complex SQL queries for monthly stock reports", "Wrote complex SQL"),
        ("Experience in studying customer feedback for the weekly product meeting", "Studied customer"),
    ],
)
def test_there_is_a_suggestion_even_if_every_answer_is_refused(answers, old, expected):
    """Bullets in this style often ended with "No better version was found."."""
    answers.next.extend(["Led 12 cloud projects at Contoso", old, ""])
    result = improve(old)

    assert result.new_text.startswith(expected)
    assert result.new_text.rstrip(".").endswith("by [X%]")
    assert result.new_score > result.old_score
    assert find_problem(old, result.new_text) is None


def test_a_version_below_8_is_shown_with_what_is_missing(answers):
    answers.next.extend(["Supported writing unit tests using JUnit and Mockito"] * 3)
    result = improve("Involved in writing unit tests using JUnit and Mockito")

    assert result.new_text == "Supported writing unit tests using JUnit and Mockito, improving [task] by [X%]"
    assert result.new_score == 6
    assert result.missing == ["Starts with a strong action verb", "Contains a real number"]


def test_invented_result_is_replaced_by_a_gap(answers):
    answers.next.append("Built Power BI reports, improving customer satisfaction by 30%")
    answers.next.extend(["Built Power BI reports for Contoso"] * 2)

    assert improve(WEAK).new_text == "Built Power BI reports, improving [task] by [X%]."


def test_real_result_is_never_dropped():
    old = "Responsible for checking stock, reducing waste by 12%"
    assert rewrite._make_safe(old, "Checked stock, reducing waste by 15%") is None


def test_version_that_scores_lower_is_not_shown(answers):
    answers.next.extend(["Handled training of 12 new starters, reducing complaints"] * 3)
    result = improve("Trained 12 new starters, reducing complaints")

    assert (result.new_text, result.new_score) == (None, None)
    assert "None of the suggestions was better" in result.message
    assert result.missing == ["Is 10 to 28 words long"]


@pytest.mark.parametrize(
    ("old", "expected"),
    [
        ("Experience in designing, building and testing web pages", "Designed, built and tested web pages"),
        ("Experience in debugging and fixing defects", "Debugged and fixed defects"),
        ("Responsible for planning rotas, including booking cover", "Planned rotas, including booking cover"),
        ("Experience leading a team of 6", "Led a team of 6"),
        ("Duties included filing, data entry and booking rooms", "Handled filing, data entry and booking rooms"),
        # These cannot be reworded without breaking the grammar.
        ("Experience in building pages and writing tests", "Experience in building pages and writing tests"),
        ("Experience in accounting with Sage", "Experience in accounting with Sage"),
        ("Sold tickets to visitors", "Sold tickets to visitors"),
    ],
)
def test_rewording_by_rules(old, expected):
    assert rewrite._by_rules(old) == expected
    assert find_problem(old, expected) is None


def test_it_says_why_it_is_better(answers):
    answers.next.append(LONG_GOOD)

    assert improve(LONG).why == [
        'Starts with a strong verb, "Developed"',
        'Drops "Having experience in"',
        "Adds a result for you to complete",
    ]


def test_later_failure_keeps_the_first_candidate(monkeypatch):
    def fake(messages, seed):
        if seed:
            raise rewrite.Unavailable("no memory")
        return GOOD

    monkeypatch.setattr(rewrite, "_ask_model", fake)
    assert improve(WEAK).new_text == GOOD


@pytest.mark.parametrize(
    "old", ["Good knowledge of Docker and Jenkins", "Familiar with Docker and Jenkins"]
)
def test_knowing_a_tool_does_not_become_using_it(old):
    assert "only says the person knows it" in find_problem(old, "Applied Docker and Jenkins")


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
    monkeypatch.setattr(rewrite.ollama, "status", lambda: "running")
    response = client.post("/rewrite", json={"bullet": WEAK})

    assert rewrite.status() == "not installed"
    assert response.status_code == 503
    assert f"The language model {config.REWRITE_MODEL} is not downloaded" in response.json()["detail"]
    assert "download_ollama.py" in response.json()["detail"]


def test_missing_ollama_gives_a_clear_message(client, monkeypatch):
    monkeypatch.setattr(rewrite.ollama, "status", lambda: "not installed")
    response = client.post("/rewrite", json={"bullet": WEAK})

    assert response.status_code == 503
    assert response.json()["detail"].startswith("Ollama is not installed.")


def test_ollama_that_does_not_start_gives_a_clear_message(client, monkeypatch):
    monkeypatch.setattr(rewrite, "status", lambda: "stopped")
    monkeypatch.setattr(rewrite.ollama, "status", lambda: "stopped")
    monkeypatch.setattr(rewrite.ollama, "start", lambda: None)
    response = client.post("/rewrite", json={"bullet": WEAK})

    assert response.status_code == 503
    assert "did not start" in response.json()["detail"]


def test_failure_does_not_log_the_bullet(monkeypatch, caplog):
    def fail(port, path, data, seconds):
        raise OSError(f"Problem near {json.loads(data)['messages']}")

    monkeypatch.setattr(rewrite, "status", lambda: "running")
    monkeypatch.setattr(rewrite.ollama, "status", lambda: "running")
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
