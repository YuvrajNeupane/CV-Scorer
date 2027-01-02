import socket
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import config, grammar, meaning
from server.main import app
from server.score import ScoreError, score

CVS = Path(__file__).parent / "fixtures" / "cvs"
ANALYST_JOB = """Data Analyst
Requirements
• SQL, Excel and Power BI are essential.
• You will build weekly sales reports for managers.
Desirable
• Python
• Tableau
"""
HOTEL_JOB = """Hotel Duty Manager
Requirements
• Experience of front office, housekeeping and hospitality.
• You will lead a team, train new starters and look after the booking system.
Desirable
• Food hygiene
• Budgeting
"""

needs_model = pytest.mark.skipif(
    not (config.MODEL_PATH / "model.safetensors").exists(), reason="the model is not downloaded"
)


@pytest.fixture(params=["with model", "without model"])
def model(request, monkeypatch):
    """Run a test both with the meaning-match model and as if it were missing."""
    if request.param == "without model":
        monkeypatch.setattr(meaning, "similarity", lambda cv_text, work: None)
    elif not (config.MODEL_PATH / "model.safetensors").exists():
        pytest.skip("the model is not downloaded")


def cv(name="data_analyst"):
    return (CVS / f"{name}.txt").read_text(encoding="utf-8")


def codes(notes):
    return {note["code"] for note in notes}


# --- What the plan asks for ------------------------------------------------


@pytest.mark.parametrize(
    ("job", "matching", "unrelated"),
    [
        (ANALYST_JOB, "data_analyst", "hotel_management"),
        (HOTEL_JOB, "hotel_management", "data_analyst"),
        (ANALYST_JOB, "data_analyst", "chef_plain"),
        (HOTEL_JOB, "hotel_management", "it_support"),
    ],
)
def test_matching_cv_scores_clearly_higher(model, job, matching, unrelated):
    good, poor = score(cv(matching), job), score(cv(unrelated), job)

    assert good.total >= poor.total + 15
    assert good.sub_scores["job_match"] >= poor.sub_scores["job_match"] + 40


def test_same_input_always_gives_the_same_score(model):
    assert score(cv(), ANALYST_JOB) == score(cv(), ANALYST_JOB)
    assert score(cv()) == score(cv())


def test_removing_a_required_skill_lowers_the_score(model):
    before = score(cv(), ANALYST_JOB)
    after = score(cv().replace("Power BI", "charts"), ANALYST_JOB)

    assert after.total < before.total
    assert "Power BI" in [skill.name for skill in after.missing_skills]


def test_required_skill_costs_more_than_a_preferred_one(model):
    without_required = score(cv().replace("SQL, ", ""), ANALYST_JOB)
    without_preferred = score(cv().replace("Python, ", ""), ANALYST_JOB)

    assert without_required.sub_scores["job_match"] < without_preferred.sub_scores["job_match"]


def test_repeating_a_keyword_earns_nothing(model):
    repeated = cv() + "Python, SQL, Power BI, Excel\n" * 20

    assert score(repeated, ANALYST_JOB).total == score(cv(), ANALYST_JOB).total


# --- Parts of the result ---------------------------------------------------


def test_weights_add_up_to_100():
    assert sum(config.WEIGHTS.values()) == 100
    assert config.SKILLS_SHARE + config.MEANING_SHARE == config.WEIGHTS["job_match"]


def test_grammar_is_left_out_and_the_rest_scaled_up(monkeypatch):
    monkeypatch.setattr(meaning, "similarity", lambda cv_text, work: 1.0)
    result = score(cv(), "SQL, Excel, Power BI, Python", layout_warnings=[])
    parts = result.sub_scores

    assert parts["grammar"] is None
    assert result.grammar_issues == []
    assert "grammar" in codes(result.unavailable)
    assert (parts["job_match"], parts["ats_format"]) == (100, 100)
    assert result.total == pytest.approx((50 * 100 + 25 * parts["writing"] + 15 * 100) / 90, abs=1)


def test_grammar_mistakes_lower_the_total(monkeypatch):
    monkeypatch.setattr(grammar, "check", lambda text, language="en-GB": [])
    clean = score(cv(), ANALYST_JOB)
    issue = grammar.Issue("teh", "Possible spelling mistake", ["the"], "teh report")
    monkeypatch.setattr(grammar, "check", lambda text, language="en-GB": [issue] * 3)
    poor = score(cv(), ANALYST_JOB)

    assert (clean.sub_scores["grammar"], poor.sub_scores["grammar"]) == (100, 70)
    assert poor.total == clean.total - 3
    assert poor.grammar_issues == [issue] * 3
    assert "grammar" not in codes(poor.unavailable)


def test_missing_model_is_reported(monkeypatch):
    monkeypatch.setattr(config, "MODEL_PATH", Path("does-not-exist"))
    monkeypatch.setattr(meaning, "_model", None)

    assert "meaning" in codes(score(cv(), ANALYST_JOB).unavailable)


@pytest.mark.parametrize(
    "name, profile",
    [
        ("data_analyst", "data_analyst"),
        ("it_support", "it_support"),
        ("hotel_management", "hotel_management"),
        ("java_developer", "java_full_stack"),
    ],
)
def test_closest_profile_is_picked(model, name, profile):
    result = score(cv(name))

    assert result.label == "General score"
    assert result.profile.id == profile
    assert "general_score" in codes(result.warnings)


def test_every_field_can_be_chosen():
    offered = score(cv()).profiles

    files = {path.stem for path in (Path(config.__file__).parent / "profiles").glob("*.json")}
    assert {choice["id"] for choice in offered} == files - {"general"}
    for choice in offered:
        assert score(cv(), profile_id=choice["id"]).profile.name == choice["name"]


def test_job_description_takes_priority_over_a_field():
    result = score(cv(), ANALYST_JOB, profile_id="hotel_management")

    assert result.profile is None
    assert result.total == score(cv(), ANALYST_JOB).total


def test_profile_can_be_changed(model):
    result = score(cv(), profile_id="hotel_management")

    assert result.profile.id == "hotel_management"
    assert result.sub_scores["job_match"] < score(cv()).sub_scores["job_match"]


def test_cv_from_another_field_gives_a_warning():
    assert "no_strong_role" in codes(score(cv("nurse_spaced_headings")).warnings)
    assert "no_strong_role" not in codes(score(cv("data_analyst_full")).warnings)


def test_job_with_few_known_skills_gives_a_warning():
    assert "few_skills" in codes(score(cv(), "We need a friendly florist.").warnings)
    assert "few_skills" not in codes(score(cv(), ANALYST_JOB).warnings)


def test_layout_problems_lower_the_format_score():
    def ats(warnings):
        return score(cv(), layout_warnings=warnings).sub_scores["ats_format"]

    assert ats([]) == 100
    assert ats([]) > ats(["table"]) > ats(["columns"]) > ats(["columns", "table"])


def test_unknown_layout_is_reported():
    assert "layout_unknown" in codes(score(cv()).warnings)
    assert "layout_unknown" not in codes(score(cv(), layout_warnings=[]).warnings)


def test_missing_headings_lower_the_format_score():
    text = cv().replace("Education\n", "")

    assert score(text).sub_scores["ats_format"] < score(cv()).sub_scores["ats_format"]


def test_cv_without_bullets_still_gets_a_score():
    result = score("Morgan Example\nSkills\nSQL")

    assert result.sub_scores["writing"] == 0
    assert "no_bullets" in codes(result.warnings)


@needs_model
def test_same_work_in_other_words_is_recognised():
    work = "Prepare weekly figures for area managers."

    assert meaning.similarity("Built sales reports for regional managers every week.", work) > (
        meaning.similarity("Cooked seasonal food in a busy pub kitchen.", work) + 0.3
    )


@needs_model
def test_model_works_with_the_network_blocked(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("something tried to use the network")

    monkeypatch.setattr(meaning, "_model", None)  # load it again from the disk
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)

    assert meaning.similarity(cv(), ANALYST_JOB) > 0.5


# --- Bad input and the /score route ----------------------------------------


def test_bad_input_is_refused():
    with pytest.raises(ScoreError, match="no text"):
        score("  \n ")
    with pytest.raises(ScoreError, match="profile"):
        score(cv(), profile_id="astronaut")


@pytest.fixture
def client():
    return TestClient(app, base_url=f"http://{config.HOST}:{config.PORT}")


def test_route_returns_the_score(client):
    sent = {"cv_text": cv(), "job_description": ANALYST_JOB, "layout_warnings": ["columns"]}
    response = client.post("/score", json=sent)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == score(cv(), ANALYST_JOB, layout_warnings=["columns"]).total
    assert body["missing_skills"] == [{"name": "Tableau", "required": False}]
    assert {"text", "score", "checks"} == set(body["bullets"][0])


@pytest.mark.parametrize(
    ("sent", "status"),
    [
        ({"cv_text": ""}, 422),
        ({"cv": "Morgan"}, 422),
        ({"cv_text": "Morgan", "profile": "astronaut"}, 422),
        ({"cv_text": "Morgan " * 10_000}, 413),
    ],
)
def test_route_refuses_bad_input_without_repeating_it(client, sent, status):
    response = client.post("/score", json=sent)

    assert response.status_code == status
    assert "Morgan" not in response.text


def test_route_refuses_other_websites(client):
    response = client.post("/score", json={"cv_text": "x"}, headers={"Origin": "https://example.com"})

    assert response.status_code == 403
