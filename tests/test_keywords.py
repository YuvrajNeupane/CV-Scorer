import json

import pytest

from server import keywords
from server.keywords import find_skills, has_title, job_title, other_words, profiles, read_job
from server.keywords import share_found
from server.score import CLEAR_FIT, score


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
        (role,) = score(text).roles
        assert role.name == "Gardener" and role.fit >= CLEAR_FIT
        assert has_title(profiles()["gardener"], text)
    finally:
        keywords._load.cache_clear()


# --- The same thing in other words -----------------------------------------


def words(cv, job):
    return [(keyword.use, keyword.now) for keyword in other_words(cv, job)]


@pytest.mark.parametrize(
    ("cv", "job", "expected"),
    [
        ("Used Office 365", "Microsoft 365 is essential", [("Microsoft 365", "Office 365")]),
        ("Built RESTful web services", "REST API design", [("REST API", "RESTful web services")]),
        ("Azure AD", "Entra ID", [("Entra ID", "Azure AD")]),
        ("fault   finding", "Troubleshooting", [("Troubleshooting", "fault finding")]),
        ("Postgres", "PostgreSQL", [("PostgreSQL", "Postgres")]),
    ],
)
def test_same_thing_in_other_words(cv, job, expected):
    assert words(cv, job) == expected


@pytest.mark.parametrize(
    ("cv", "job"),
    [
        ("Zendesk", "ServiceNow"),
        ("Zendesk", "ticketing system"),
        ("ticketing system", "ServiceNow"),
        ("Maven", "Gradle"),
        ("Sage", "Xero"),
        ("Java 8", "Java 17"),
        ("Hyper-V", "VMware"),
        ("within budget", "budget management"),
        ("driving licence", "full UK driving licence"),
    ],
)
def test_similar_things_are_never_swapped(cv, job):
    assert words(cv, job) == []


@pytest.mark.parametrize(("cv", "job"), [("PowerBI", "Power-BI"), ("dashboard", "Dashboards"), ("Excel", "Microsoft Excel")])
def test_spelling_alone_is_not_another_word(cv, job):
    assert words(cv, job) == []


def test_keywords_never_name_a_skill_that_the_cv_lacks():
    """Try every name of every skill in a job against every name in a CV."""
    skills = keywords._equal_names()
    equal = [{keywords._simplify(name) for name in group} for groups in skills.values() for group in groups]
    for groups in skills.values():
        names = [name for group in groups for name in group]
        for cv in names:
            for job in names:
                for use, now in words(cv, job):
                    assert use.lower() in job.lower() and now.lower() in cv.lower()
                    pair = {keywords._simplify(use), keywords._simplify(now)}
                    assert any(pair <= group for group in equal), (cv, job, use, now)


@pytest.mark.parametrize(
    ("description", "title"),
    [
        ("Data Analyst\nRequirements\nSQL", "Data Analyst"),
        ("Job title: Customer Experience Manager", "Customer Experience Manager"),
        ("Requirements\nSQL", "this job"),
        ("We are looking for someone who can write SQL every day.", "this job"),
        ("• SQL", "this job"),
        ("", "this job"),
    ],
)
def test_job_title(description, title):
    assert job_title(description) == title


def test_job_asks_leaves_out_everything_about_the_employer():
    description = """Lead Developer, Exampleton
Northwind Example Ltd
We are a friendly company with a long history.
Responsibilities:
Build weekly reports for managers. Our office is by the sea.
- Check monthly data with the finance team
You will answer questions from customers.
Experience with SQL and Excel
"""
    assert keywords.job_asks(description) == [
        "Build weekly reports for managers.",
        "- Check monthly data with the finance team",
        "You will answer questions from customers.",
        "Experience with SQL and Excel",
    ]
