import json
import re
from collections import Counter
from pathlib import Path

import pytest

from server import meaning, rewrite
from server.keywords import PROFILE_FOLDER, find_skills, profiles, title_in
from server.roles import MOST_SUGGESTED, likely_field, likely_roles
from server.score import MOST_ROLES, STRONG_FIT, score

CVS = Path(__file__).parent / "fixtures" / "cvs"
FILES = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in PROFILE_FOLDER.glob("*.json")}
ROLES = {name: data for name, data in FILES.items() if not data.get("shared")}

needs_model = pytest.mark.skipif(not meaning.is_available(), reason="The meaning-match model is not installed")


def cv(name):
    return (CVS / f"{name}.txt").read_text(encoding="utf-8")


def ids(result):
    return [role.id for role in result.roles]


# --- The files -------------------------------------------------------------


def test_there_are_39_roles_in_9_fields():
    assert len(ROLES) == 39
    assert set(Counter(data["field"] for data in ROLES.values())) == {
        "Data", "IT", "Software", "Business and office", "Finance", "Marketing, sales and retail",
        "Hospitality", "Health, care and education", "Logistics",
    }  # fmt: skip


@pytest.mark.parametrize("role", sorted(ROLES))
def test_every_role_is_complete(role):
    """The size is similar, so that the fit means the same for each of them."""
    data = ROLES[role]
    names = [skill["name"] for skill in data["skills"]]

    assert 25 <= len(names) == len(set(names)) <= 32
    assert 8 <= sum(skill.get("core", False) for skill in data["skills"]) <= 10
    assert 6 <= len(data["typical_work"]) <= 7
    assert all(4 <= len(work.split()) <= 18 and work.endswith(".") for work in data["typical_work"])
    assert len(data["titles"]) >= 7


def test_a_job_title_belongs_to_one_role():
    titles = Counter(title.lower() for data in ROLES.values() for title in data["titles"])

    assert [title for title, count in titles.items() if count > 1] == []


def test_every_skill_is_described_in_one_place():
    described = Counter(
        skill["name"] for data in FILES.values() for skill in data["skills"] if skill.keys() & {"also", "related", "esco"}
    )

    assert [name for name, count in described.items() if count > 1] == []


def test_many_skills_have_their_esco_name():
    official = {skill["name"]: skill["esco"] for data in FILES.values() for skill in data["skills"] if "esco" in skill}

    assert len(official) > 200
    assert official["Budgeting"] == "manage budgets"
    assert "Budgeting" in find_skills("I manage budgets for two teams")


@pytest.mark.parametrize(
    "text",
    [
        "I worked there from 2018 till now",
        "In order to help, I am a patient and friendly person",
        "Reduced page loading time by driving growth",
        "This product covers most needs and displays a custom message",
        "Meeting the needs of our users",
    ],
)
def test_ordinary_words_are_not_skills(text):
    assert find_skills(text) == set()


# --- Which roles are shown -------------------------------------------------


@needs_model
def test_data_cv_gets_data_roles_only():
    result = score(cv("data_analyst_full"))

    assert ids(result) == ["data_analyst", "bi_analyst"]
    assert result.field == "Data" and result.profile.id == "data_analyst"
    likely = {profile.id for profile in likely_roles(cv("data_analyst_full"))}
    assert not likely & {"java_full_stack", "hotel_management"}
    assert "no_strong_role" not in {note["code"] for note in result.warnings}


@needs_model
def test_hotel_cv_gets_hotel_roles_only():
    result = score(cv("hotel_manager_full"))

    assert ids(result)[0] == "hotel_management"
    assert {role.field for role in result.roles} == {"Hospitality"} == {result.field}
    assert not {profile.field for profile in likely_roles(cv("hotel_manager_full"))} & {"Data", "Software", "IT"}


@needs_model
@pytest.mark.parametrize("path", sorted(CVS.glob("*.txt")), ids=lambda path: path.stem)
def test_only_strong_roles_are_shown_or_else_the_best_one(path):
    result = score(path.read_text(encoding="utf-8"))
    fits = [role.fit for role in result.roles]

    assert 1 <= len(fits) <= MOST_ROLES and fits == sorted(fits, reverse=True)
    strong = min(fits) >= STRONG_FIT
    assert strong or len(fits) == 1
    assert ("no_strong_role" in {note["code"] for note in result.warnings}) == (not strong)


@needs_model
@pytest.mark.parametrize("role", sorted(ROLES))
def test_a_cv_about_the_work_of_a_role_gets_that_role(role):
    """The title is only one of the common ones, so this tests the mapping too."""
    data = ROLES[role]
    core = [skill["name"] for skill in data["skills"] if skill.get("core")]
    work = "\n".join(f"• {task}" for task in data["typical_work"])
    text = f"Robin Placeholder\n{data['titles'][0].title()}, Example Ltd\n{work}\nSkills\n{', '.join(core)}"

    result = score(text)

    assert result.roles[0].id == role
    assert result.roles[0].fit >= STRONG_FIT


@pytest.mark.parametrize(
    ("line", "role"),
    [
        ("Reporting Analyst, Northwind Example Ltd", "data_analyst"),
        ("Power BI Developer | Jan 2020 – Present", "bi_analyst"),
        ("Front Desk Agent", "hotel_receptionist"),
        ("Staff Nurse, Exampleton Royal Infirmary", "registered_nurse"),
        ("Sales Assistant – Placeholder Shoes", "retail_assistant"),
        ("Commis Chef at Madeup Bistro", "chef"),
        ("HGV Driver, Tailspin Example Freight", "delivery_driver"),
    ],
)
def test_common_job_titles_count_as_a_role(line, role):
    text = f"Robin Placeholder\n{line}\n• Worked with people every day."

    assert title_in(profiles()[role], text)
    assert role in {profile.id for profile in likely_roles(text)}


def test_a_job_title_of_somebody_else_does_not_count():
    assert title_in(profiles()["hotel_management"], "• Wrote reports for the hotel manager") == ""


@needs_model
def test_only_a_few_roles_are_scored():
    for name in ("data_analyst_full", "hotel_manager_full", "accountant"):
        assert len(likely_roles(cv(name))) <= MOST_SUGGESTED + 5


# --- The same answer every time --------------------------------------------


def test_the_large_language_model_is_never_asked(monkeypatch):
    def asked(*args, **options):
        raise AssertionError("the language model was asked")

    before = [score(cv(name)).roles for name in ("data_analyst_full", "hotel_manager_full")]
    monkeypatch.setattr(rewrite, "improve", asked)
    monkeypatch.setattr(rewrite, "_ask_model", asked)
    monkeypatch.setattr(rewrite.ollama, "start", asked)
    monkeypatch.setattr(rewrite, "status", lambda: "not installed")
    after = [score(cv(name)).roles for name in ("data_analyst_full", "hotel_manager_full")]

    assert before == after


def test_roles_are_found_without_the_meaning_model(monkeypatch):
    monkeypatch.setattr(meaning, "_load", lambda: None)

    assert len(likely_roles(cv("data_analyst_full"))) == 39
    assert score(cv("data_analyst_full")).roles[0].id == "data_analyst"
    assert score(cv("hotel_manager_full")).roles[0].id == "hotel_management"
    assert likely_field(cv("hotel_manager_full")) == "Hospitality"


def test_panel_uses_the_same_limit_for_a_strong_fit():
    panel = (Path(__file__).parent.parent / "panel-src" / "src" / "CvPanel.tsx").read_text(encoding="utf-8")

    assert re.findall(r"const STRONG_FIT = (\d+)", panel) == [str(STRONG_FIT)]
    assert "Your CV is not a strong fit for any role yet." in panel
