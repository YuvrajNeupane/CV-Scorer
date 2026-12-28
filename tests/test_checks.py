from pathlib import Path

import pytest

from server import meaning
from server.score import score

CVS = Path(__file__).parent / "fixtures" / "cvs"


@pytest.fixture(autouse=True)
def without_model(monkeypatch):
    monkeypatch.setattr(meaning, "similarity", lambda cv_text, work: None)


def cv(name="java_developer"):
    return (CVS / f"{name}.txt").read_text(encoding="utf-8")


def check(text, name, layout=()):
    return next(item for item in score(text, layout_warnings=layout).checks if item.name == name)


def test_good_cv_passes_every_check():
    assert {item.status for item in score(cv() + EXTRA, layout_warnings=[]).checks} == {"good"}


# The invented CV is short, so this makes it a normal length.
EXTRA = "Projects\n" + "Helped a local club to plan a new website for its members. " * 4


@pytest.mark.parametrize("name", ["data_analyst", "it_support", "hotel_management", "accountant"])
def test_name_is_found(name):
    assert check(cv(name), "Name").status == "good"


@pytest.mark.parametrize(
    "old, new, name, words",
    [
        ("Robin Placeholder\n", "Robin\n", "Name", "first and last"),
        ("Robin Placeholder\n", "", "Name", "No name"),
        ("07700 900789", "", "Contact details", "phone number"),
        ("Education\n", "", "Sections", "Education"),
        ("Mar 2022 – Present", "", "Experience", None),
        ("Mar 2022 – Present", "Mar 2012 – May 2014", "Experience", "most recent job first"),
        ("• Reduced", "Date of birth: 1 May 1990\n• Reduced", "UK format: personal details", "birth"),
    ],
)
def test_problem_is_found(old, new, name, words):
    result = check(cv().replace(old, new), name)

    if words is None:
        assert result.message.startswith("1 job date found")
    else:
        assert result.status == "improve" and words in " ".join([result.message, *result.items])


def test_missing_job_dates_are_found():
    text = cv().replace("Mar 2022 – Present", "").replace("Jun 2018 – Feb 2022", "")

    assert "No job dates" in check(text, "Experience").message


def test_skills_and_tools_are_listed():
    message = check(cv(), "Skills and tools").message

    for skill in ("Java", "Spring Boot", "React", "TypeScript", "Kubernetes", "CSS"):
        assert skill in message


def test_layout_is_reported():
    assert check(cv(), "ATS layout", ["table"]).status == "improve"
    assert check(cv(), "ATS layout", None).status == "unknown"


def test_long_cv_is_reported():
    assert "two pages" in check(cv() + "word " * 1200, "UK format: length").message
    assert check(cv() + "word " * 1200, "UK format: length").status == "improve"


def test_same_openings_are_reported():
    bullets = "".join(f"• Having experience of tool number {n}\n" for n in range(4))

    result = check(cv().replace("• Built", f"{bullets}• Built", 1), "Bullet openings")

    assert "“Having” (4 times)" in result.message
    assert result.items == [f"“Having”: bullets {result.bullets[0] + 1} to {result.bullets[-1] + 1}"]
    assert len(result.bullets) == 4
    assert result.where == result.items[0].split(": ")[1].capitalize()


def test_ai_wording_lists_phrases_but_never_accuses():
    text = cv() + "Leveraging robust, cutting-edge tools to deliver seamless results.\n"
    result = check(text, "AI-sounding wording")

    assert result.status == "improve"
    assert result.items == ["“leveraging”", "“robust”", "“cutting-edge”", "“seamless”"]
    assert result.bullets == []
    assert "people use them too" in result.message
    assert check(cv(), "AI-sounding wording").status == "good"


def test_checks_do_not_change_the_score():
    before = score(cv(), layout_warnings=[])
    after = score(cv().replace("Robin Placeholder", "Robin"), layout_warnings=[])

    assert before.checks != after.checks
    assert before.total == after.total
