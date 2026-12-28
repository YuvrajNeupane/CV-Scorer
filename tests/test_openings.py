import re

import pytest
from fastapi.testclient import TestClient

from server import config, meaning, openings, rewrite
from server.bullets import score_bullet
from server.main import app
from server.openings import repeated_openings, suggest

SUPPORTED = [
    "Supported the rollout of a new booking system in four hotels",
    "Supported the sales team with weekly reports in Excel",
    "Supported 40 users with laptop and network problems every day",
    "Resolved 30 tickets a week in ServiceNow",
]


def verbs(bullet):
    return [opening.verb for opening in suggest([bullet], [0])[0].verbs]


def test_each_bullet_gets_formal_verbs_that_fit_it():
    choices = suggest(SUPPORTED, [0, 1, 2])

    assert [choice.bullet for choice in choices] == [0, 1, 2]
    assert all(4 <= len(choice.verbs) <= openings.MOST_VERBS for choice in choices)
    things, people = ({opening.verb for opening in choice.verbs} for choice in choices[:2])
    assert {"Coordinated", "Delivered", "Facilitated"} <= things
    assert {"Enabled", "Advised"} <= people and "Delivered" not in people


def test_only_the_first_words_change():
    for bullet, choice in zip(SUPPORTED, suggest(SUPPORTED, [0, 1, 2])):
        rest = bullet.removeprefix("Supported")
        for opening in choice.verbs:
            assert opening.text == opening.verb + rest
            assert opening.score == score_bullet(opening.text).score


@pytest.mark.parametrize(
    "bullet",
    [
        "Good knowledge of Excel and Power BI",
        "Reported to the regional manager in Leeds",
        "Helped customers find the right product",
        "Excel",
        "",
    ],
)
def test_nothing_is_offered_when_another_verb_would_be_wrong(bullet):
    assert verbs(bullet) == []


def test_a_bigger_role_or_a_result_is_never_claimed():
    offered = {verb for bullet in SUPPORTED for verb in verbs(bullet)}

    assert not offered & {"Led", "Headed", "Directed", "Managed", "Streamlined"}
    # It says that something became simpler, so the bullet must say so too.
    assert any(verb.startswith("streamlined|") for verb in openings._alternatives("Supported faster checks in Excel"))


def test_a_verb_that_already_starts_two_bullets_is_not_offered():
    others = ["Coordinated two events for new staff", "Coordinated the move to a new office"]
    bullets = [*SUPPORTED[:1], *others]

    assert "Coordinated" in verbs(SUPPORTED[0])
    assert "Coordinated" not in {opening.verb for opening in suggest(bullets, [0])[0].verbs}


def test_same_bullets_always_get_the_same_verbs():
    assert suggest(SUPPORTED, [0, 1, 2]) == suggest(SUPPORTED, [0, 1, 2])


def test_verbs_are_offered_without_the_meaning_model(monkeypatch):
    monkeypatch.setattr(meaning, "closest_lines", lambda text, cv_text: [])

    assert len(verbs(SUPPORTED[0])) >= 4


def test_every_form_of_every_verb_is_a_word():
    names = {name for table in (openings._FOR_PEOPLE, openings._FOR_THINGS, openings._WITH_WORD)
             for options in table.values() for name in options.split()}
    past = {openings._form(name, "past") for name in names}

    assert {"supplied", "oversaw", "planned", "set up", "carried out", "took part in", "modelled"} <= past
    wrong = r"[^aeiou]yed\b|eeed|(?:build|overs?ee|undertak|teach|writ|tak)ed\b"
    assert [word for word in past if re.search(wrong, word)] == []


def test_repeated_openings_name_the_bullets():
    bullets = [score_bullet(text) for text in SUPPORTED]

    assert repeated_openings(bullets) == {"supported": [0, 1, 2]}
    assert repeated_openings(bullets[1:]) == {}


def test_route_needs_no_language_model(monkeypatch):
    def asked(*args, **options):
        raise AssertionError("the language model was asked")

    monkeypatch.setattr(rewrite, "improve", asked)
    monkeypatch.setattr(rewrite.ollama, "start", asked)
    client = TestClient(app, base_url=f"http://{config.HOST}:{config.PORT}")

    response = client.post("/verbs", json={"bullets": SUPPORTED, "numbers": [1, 99]})

    assert response.status_code == 200
    [choice] = response.json()
    assert choice["bullet"] == 1 and set(choice["verbs"][0]) == {"verb", "text", "score"}
    too_many = {"bullets": ["a"] * (config.MAX_BULLETS + 1), "numbers": []}
    assert client.post("/verbs", json=too_many).status_code == 422
