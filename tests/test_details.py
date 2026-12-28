from pathlib import Path

import pytest

from server import grammar, meaning
from server.details import _agree, split
from server.score import CLEAR_FIT, score

FIXTURES = Path(__file__).parent / "fixtures"
CVS = sorted(path.stem for path in (FIXTURES / "cvs").glob("*.txt"))
JOBS = {
    "no job": "",
    "analyst": (FIXTURES / "other" / "advert_analyst.txt").read_text(encoding="utf-8"),
    "hotel": (FIXTURES / "other" / "advert_hotel.txt").read_text(encoding="utf-8"),
    "no known skills": "We need a friendly florist.",
}
SETTINGS = {
    "everything works": ([], 0.7, 0),
    "a poor layout and many mistakes": (["columns", "table", "text_box", "no_text"], 0.31, 40),
    "nothing optional works": (None, None, None),
}


def cv(name):
    return (FIXTURES / "cvs" / f"{name}.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("setting", SETTINGS)
@pytest.mark.parametrize("name", CVS)
def test_points_always_add_up(monkeypatch, name, setting):
    layout, similar, mistakes = SETTINGS[setting]
    issue = grammar.Issue("teh", "Possible spelling mistake", ["the"], "teh report")
    monkeypatch.setattr(meaning, "similarity", lambda cv_text, work: similar)
    monkeypatch.setattr(grammar, "check", lambda text: None if mistakes is None else [issue] * mistakes)

    for job in JOBS.values():
        result = score(cv(name), job, layout_warnings=layout)

        assert sum(part.max for part in result.parts) == 100
        assert sum(part.score for part in result.parts) == result.total
        for part in result.parts:
            earned = [item.points for item in part.details if item.points > 0]
            lost = [item.points for item in part.details if item.points < 0]
            assert sum(earned) == part.score, part
            assert sum(lost) == part.score - part.max, part
            assert 0 not in [item.points for item in part.details]
            # The panel uses the title to tell them apart.
            titles = [item.title for item in part.details]
            assert len(titles) == len(set(titles))
            for item in part.details:
                assert (item.level == "good") == (item.points > 0)
        assert all(any(item in part.details for part in result.parts) for item in result.findings)


@pytest.mark.parametrize(
    ("total", "shares", "expected"),
    [(10, [1, 1, 1], [4, 3, 3]), (3, [5, 0, 1], [3, 0, 0]), (0, [1, 2], [0, 0]), (0, [], []), (7, [0.2], [7])],
)
def test_split(total, shares, expected):
    assert split(total, shares) == expected


def test_missing_skills_are_named_in_the_details():
    result = score(cv("data_analyst"), JOBS["hotel"])
    lost = " ".join(item.reason for item in result.parts[0].details if item.points < 0)

    assert result.parts[0].name == "Job match"
    assert all(skill.name in lost for skill in result.missing_skills)


def test_a_part_that_is_unavailable_shares_out_its_points(monkeypatch):
    monkeypatch.setattr(grammar, "check", lambda text: None)

    parts = score(cv("data_analyst")).parts

    assert [part.name for part in parts] == ["Role match", "Writing", "ATS format"]
    assert [part.max for part in parts] == [55, 28, 17]


# --- Roles -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "role"),
    [
        ("data_analyst", "data_analyst"),
        ("it_support", "it_support"),
        ("hotel_management", "hotel_management"),
        ("java_developer", "java_full_stack"),
    ],
)
def test_every_role_is_compared_and_the_best_comes_first(name, role):
    result = score(cv(name))
    fits = [item.fit for item in result.roles]

    assert {item.id for item in result.roles} == {item["id"] for item in result.profiles}
    assert fits == sorted(fits, reverse=True)
    assert result.roles[0].id == result.profile["id"] == role
    assert fits[0] >= CLEAR_FIT > fits[1]


def test_fit_is_the_same_as_the_role_match():
    for role in score(cv("java_developer")).roles:
        chosen = score(cv("java_developer"), profile_id=role.id)
        assert chosen.sub_scores["job_match"] == role.fit


def test_choosing_a_role_keeps_the_list_of_roles():
    assert score(cv("data_analyst"), profile_id="it_support").roles == score(cv("data_analyst")).roles


def test_panel_uses_the_same_limit_for_a_clear_role():
    panel = Path(__file__).parent.parent / "panel-src" / "src" / "CvPanel.tsx"
    assert f"best.fit >= {CLEAR_FIT}" in panel.read_text(encoding="utf-8")


def test_one_bullet_reads_as_one():
    assert _agree(1, "do not show a result") == "does not show a result"
    assert _agree(1, "have no number") == "has no number"
    assert _agree(1, "are too short or too long") == "is too short or too long"
    assert _agree(1, "say clearly what was done") == "says clearly what was done"
    assert _agree(2, "have no number") == "have no number"
