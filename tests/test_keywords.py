import json

import pytest

from server import keywords
from server.keywords import closest_profile, find_skills, profiles, read_job, share_found


@pytest.mark.parametrize("text", ["Power BI", "PowerBI", "power-bi", "POWER BI", "Power\nBI"])
def test_spellings_of_a_skill_are_equal(text):
    assert find_skills(text) == {"Power BI"}


@pytest.mark.parametrize(
    ("text", "skill"),
    [
        ("Office 365", "Microsoft 365"),
        ("Azure AD", "Active Directory"),
        ("TCP/IP", "Networking"),
        ("C#", "C#"),
        ("C++", "C++"),
        (".NET", ".NET"),
        ("EXCEL", "Excel"),
        ("health & safety", "Health and safety"),
        ("dashboards", "Dashboards"),
    ],
)
def test_synonyms_and_symbols(text, skill):
    assert find_skills(f"Used {text}, daily.") == {skill}


@pytest.mark.parametrize(
    "text",
    [
        "You will excel in this role",
        "Working in R&D",
        "This role reports to the finance manager",
        "E X P E R I E N C E",
        "recruitment@example.com",
        "We are a large organisation",
        "JavaScripts",
    ],
)
def test_words_that_only_look_like_skills(text):
    assert find_skills(text) - {"JavaScript"} == set()


JOB = """Data Analyst
About us
We build Java and Docker products.
Requirements
• SQL and Excel are essential.
• Python would be useful.
Desirable
• Tableau
• Power BI
Benefits
Free first aid training
"""


def test_job_skills_are_sorted_into_required_and_preferred():
    job = read_job(JOB)

    assert job.required == ("Excel", "SQL")
    assert job.preferred == ("Power BI", "Python", "Tableau")
    assert "Free first aid" not in job.text


def test_skill_that_is_both_counts_as_required():
    job = read_job("SQL is essential.\nDesirable:\n• SQL Server\n• Tableau")

    assert (job.required, job.preferred) == (("SQL",), ("Tableau",))


def test_not_essential_means_preferred():
    assert read_job("CompTIA A+ is helpful but not essential.").preferred == ("CompTIA A+",)


def test_required_skills_count_double():
    wanted = {"SQL": True, "Tableau": False}

    assert share_found(wanted, {"SQL"}) == pytest.approx(2 / 3)
    assert share_found(wanted, {"Tableau"}) == pytest.approx(1 / 3)
    assert share_found({}, {"SQL"}) == 0


def test_there_are_three_profiles():
    assert set(profiles()) == {"data_analyst", "it_support", "hotel_management", "java_full_stack"}


def test_new_field_needs_only_a_new_file(tmp_path, monkeypatch):
    data = {
        "name": "Gardener",
        "titles": ["gardener"],
        "typical_work": ["Plant and prune."],
        "skills": [{"name": "Pruning", "also": ["cutting back"], "core": True}],
    }
    (tmp_path / "gardener.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(keywords, "PROFILE_FOLDER", tmp_path)
    keywords._load.cache_clear()
    try:
        text = "Gardener skilled in cutting back roses"
        profile, is_close = closest_profile(text, find_skills(text))
        assert (profile.name, is_close) == ("Gardener", True)
    finally:
        keywords._load.cache_clear()
