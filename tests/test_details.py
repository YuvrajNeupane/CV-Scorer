from pathlib import Path

import pytest

from server import grammar, meaning
from server.bullets import score_bullet
from server.details import Finding, _agree, grammar_reasons, name_bullets, split
from server.keywords import profiles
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


needs_model = pytest.mark.skipif(not meaning.is_available(), reason="needs the meaning-match model")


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
    named = [name for item in result.parts[0].details if item.points < 0 for name in item.items]

    assert result.parts[0].name == "Job match"
    assert result.missing_skills
    assert all(skill.name in named for skill in result.missing_skills)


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


# --- Every message says exactly what and where -----------------------------

WORK = """Robin Placeholder
Experience
IT Support Technician, Fabrikam Example Ltd
Mar 2021 - Present
• Resolved 30 tickets a day by phone and email, so that staff could keep working.
• Responsible for new starter accounts.
• Dealt with various printers.
"""


def lost(result, part) -> dict[str, Finding]:
    details = next(item.details for item in result.parts if item.name == part)
    return {item.problem or item.title: item for item in details if item.points < 0}


def test_writing_names_the_bullets_and_quotes_what_is_wrong():
    writing = lost(score(WORK), "Writing")

    assert writing["No real number"].bullets == [1, 2]
    assert writing["No real number"].where == "Bullets 2 and 3"
    assert writing["No strong first verb"].items == ["“Responsible”", "“Dealt”"]
    assert writing["Weak phrases"].items == ["“responsible for”", "“various”"]
    assert writing["Too short or too long"].items == ["Bullet 2 has 5 words", "Bullet 3 has 4 words"]


@pytest.mark.parametrize("name", CVS)
def test_named_bullets_are_exactly_those_that_fail_the_check(name):
    result = score(cv(name))
    checks = {
        "No strong first verb": "Starts with a strong action verb",
        "Not clear what was done": "Says clearly what was done",
        "No result or purpose": "Shows a result or purpose",
        "No real number": "Contains a real number",
        "Too short or too long": "Is 10 to 28 words long",
        "Weak phrases": "Avoids weak phrases",
    }
    for problem, finding in lost(result, "Writing").items():
        if not result.bullets:
            continue
        failing = [
            i
            for i, bullet in enumerate(result.bullets)
            if any(c.name == checks[problem] and c.points < c.out_of for c in bullet.checks)
        ]
        assert finding.bullets == failing != []


@needs_model
@pytest.mark.parametrize("name", CVS)
def test_missing_tasks_are_the_words_of_the_profile(name):
    result = score(cv(name))
    typical = [task.rstrip(".") for task in profiles()[result.profile["id"]].typical_work]
    tasks = [f for f in lost(result, "Role match").values() if "tasks" in f.title]

    assert tasks
    named = [item.split(" (closest: ")[0] for finding in tasks for item in finding.items]
    assert set(named) <= set(typical)
    assert len(named) == len(set(named))


@needs_model
def test_missing_tasks_of_a_job_are_quoted_and_point_to_the_closest_bullet():
    job = lost(score(cv("data_analyst"), JOBS["analyst"]), "Job match")
    absent = job["1 line in this job description is not described"]
    partly = job["Closest to a line in the job description that is only partly described"]

    assert absent.items == ["Strong communication skills"]
    assert absent.bullets == []  # there is no bullet to show
    assert partly.items[0] == "Work with the finance team to check monthly data (closest: bullet 2)"
    assert partly.bullets == [1]


@needs_model
def test_describing_a_task_takes_it_off_the_list():
    task = "Work with teams to understand what information they need"
    named = lambda text: [i for f in lost(score(text, profile_id="data_analyst"), "Role match").values() for i in f.items]

    assert task in named(cv("data_analyst"))
    bullet = "• Worked with five teams to understand what information they needed, saving time."
    after = named(cv("data_analyst").replace("• Built", f"{bullet}\n• Built", 1))
    assert not any(item.startswith(task) for item in after)


def test_mistakes_say_where_they_are():
    bullets = [score_bullet("Built reports for the team."), score_bullet("Wrote teh guides.")]
    issues = [
        grammar.Issue("teh", "", ["the"], "• Wrote teh guides."),
        grammar.Issue("Experiance", "", ["Experience"], "Experiance"),
    ]
    finding = grammar_reasons(80, issues, bullets).lost[0][1]

    assert finding.items == ["“teh” → “the” in bullet 2", "“Experiance” → “Experience” in “Experiance”"]
    assert finding.bullets == [1]


def test_layout_problems_name_the_page_if_it_is_known():
    page = "There is a table on page 2."
    known = lost(score(WORK, layout_warnings=["table"], layout_messages={"table": page}), "ATS format")
    unknown = lost(score(WORK, layout_warnings=["table"]), "ATS format")

    assert known["The CV has a table"].reason == page
    assert "plain lines" in unknown["The CV has a table"].reason


def test_unreadable_characters_are_found_in_their_bullet():
    text = WORK.replace("new starter", "new \N{REPLACEMENT CHARACTER}tarter")
    ats = lost(score(text, layout_warnings=["unreadable_characters"]), "ATS format")

    assert ats["Some characters cannot be read"].bullets == [1]


@pytest.mark.parametrize(
    ("bullets", "out_of", "expected"),
    [
        ([], 5, ""),
        ([3], 5, "Bullet 4"),
        ([0, 1], 5, "Bullets 1 and 2"),
        ([0, 1, 2, 6], 9, "Bullets 1 to 3 and 7"),
        ([0, 2, 4], 9, "Bullets 1, 3 and 5"),
        ([0, 1], 2, "Both bullets"),
        ([0, 1, 2], 3, "All 3 bullets"),
    ],
)
def test_name_bullets(bullets, out_of, expected):
    assert name_bullets(bullets, out_of) == expected


def test_a_problem_keeps_its_name_when_its_numbers_change():
    """The panel uses the name to keep showing the right bullets after an edit."""
    before, after = score(WORK), score(WORK.replace("new starter accounts", "40 new starter accounts"))
    assert lost(before, "Writing")["No real number"].bullets == [1, 2]
    assert lost(after, "Writing")["No real number"].bullets == [2]
