import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import config, grammar, meaning
from server.countries import _DETAILS, countries, country_name, find_country, judge
from server.main import app
from server.score import ScoreError, score

CVS = Path(__file__).parent / "fixtures" / "cvs"
FILE = json.loads((Path(config.__file__).parent / "countries.json").read_text(encoding="utf-8"))["countries"]
EU = "AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split()
DETAILS = "Date of birth: 1 May 1990\nMarital status: Single\n"


@pytest.fixture(autouse=True)
def without_model(monkeypatch):
    monkeypatch.setattr(meaning, "similarity", lambda cv_text, work: None)


def cv(extra=""):
    """An invented CV of a normal length."""
    text = (CVS / "data_analyst.txt").read_text(encoding="utf-8")
    name, rest = text.split("\n", 1)
    return f"{name}\n{extra}{rest}\nProjects\n" + "Helped a local club to plan a new website for its members. " * 12


def value(country, text, has_picture=False):
    return judge(countries()[country], text, has_picture)[1]


def rule(country, text, name, has_picture=False):
    return next(r for r in judge(countries()[country], text, has_picture)[2].rules if r.name == name)


# --- The list --------------------------------------------------------------


def test_every_country_is_complete():
    allowed = {"leave_out", "optional", "usual", None}
    assert {item["id"] for item in FILE} == {*EU, "GB", "IS", "NO", "CH", "IN", "US", "CA", "AU"}
    assert len({item["id"] for item in FILE}) == len(FILE)
    for item in FILE:
        assert {"pages", "photo", "birth", "marital", "nationality", "source", "places", "also"} <= set(item), item["id"]
        assert {item["photo"], *(item.get(key) for key in _DETAILS)} <= allowed, item["id"]
        assert countries()[item["id"]].url.startswith("https://")


def test_no_place_belongs_to_two_countries():
    places = [place for item in FILE for place in (item["name"], *item["also"], *item["places"])]
    assert len(places) == len(set(places))


# --- The score -------------------------------------------------------------


def test_score_without_a_country_is_unchanged():
    result = score(cv(DETAILS), layout_warnings=[], has_picture=True)

    assert [part.name for part in result.parts] == ["Role match", "Writing", "ATS format"]
    assert result.country is None
    assert "UK format: length" in [check.name for check in result.checks]


@pytest.mark.parametrize("country", sorted(item["id"] for item in FILE))
def test_points_add_up_for_every_country(country):
    for text, picture in ((cv(), False), (cv(DETAILS), True), (cv() + "word " * 2500, None)):
        result = score(text, layout_warnings=[], country_id=country, has_picture=picture)

        assert sum(part.max for part in result.parts) == 100
        assert sum(part.score for part in result.parts) == result.total
        assert result.parts[-1].name == "Country"
        for part in result.parts:
            assert sum(item.points for item in part.details if item.points > 0) == part.score
            assert sum(item.points for item in part.details if item.points < 0) == part.score - part.max
        assert result == score(text, layout_warnings=[], country_id=country, has_picture=picture)


def test_the_same_cv_scores_differently_by_country():
    """A date of birth and a photo are usual in Germany, and out of place in Ireland."""
    text = cv("Date of birth: 1 May 1990\n")

    assert value("DE", text, True) == 100
    assert value("IE", text, True) < 70
    assert value("IE", cv(), False) == 100


def test_country_changes_only_its_own_part():
    parts = [score(cv(DETAILS), layout_warnings=[], country_id=country).sub_scores for country in ("IE", "DE")]

    assert parts[0].pop("country") != parts[1].pop("country")
    assert parts[0] == parts[1]


def test_following_the_advice_raises_the_score():
    worst = cv(DETAILS) + "word " * 1000
    steps = [value("IE", worst, True), value("IE", worst, False), value("IE", cv(DETAILS)), value("IE", cv())]

    assert steps == sorted(steps) and len(set(steps)) == 4


def test_unknown_country_is_refused():
    with pytest.raises(ScoreError):
        score(cv(), country_id="XX")


def test_uk_checks_make_way_for_the_country():
    result = score(cv(), layout_warnings=[], country_id="IN")

    assert not [check for check in result.checks if check.name.startswith("UK")]
    assert result.country.name == "India" and not result.country.official


def test_grammar_uses_the_spelling_of_the_country(monkeypatch):
    asked = []
    monkeypatch.setattr(grammar, "check", lambda text, language="en-GB": asked.append(language) or [])
    for country in (None, "IN", "US", "CA", "AU", "DE"):
        score(cv(), country_id=country)

    assert asked == ["en-GB", "en-GB", "en-US", "en-CA", "en-AU", "en-GB"]


# --- Each rule -------------------------------------------------------------


def test_length_depends_on_the_country():
    long = cv() + "word " * 800

    assert "two pages" in rule("IE", long, "Length").text and rule("IE", long, "Length").status == "improve"
    assert rule("AU", long, "Length").status == "good"
    assert "gives no limit" in rule("DK", cv(), "Length").text
    assert rule("IE", "Morgan Example", "Length").status == "improve"


@pytest.mark.parametrize(
    "line, found",
    [
        ("Date of birth: 1 May 1990", ["date of birth"]),
        ("DOB 01/05/1990 | Married | Nationality: Examplian", ["date of birth", "marital status"]),
        ("Born 1 May 1990 in Example Town", ["date of birth"]),
        ("Age: 30, Single", ["age", "marital status"]),
        ("Gender: Female", ["gender"]),
        ("Religion: Example", ["religion"]),
        ("PPS number: 0000000", ["national ID number"]),
        ("Passport number 000", ["passport number"]),
    ],
)
def test_personal_details_are_found(line, found):
    assert rule("IE", cv(f"{line}\n"), "Personal details").items == found


@pytest.mark.parametrize(
    "line",
    [
        "• Built a gender pay gap report for the board",
        "• Gender pay gap reporting",
        "• Single sign-on for 300 staff",
        "• Age UK volunteer",
        "• Aged debt reporting",
        "• National Insurance system upgrade",
        "• Born-digital archive",
        "British citizen with the right to work in the UK",
    ],
)
def test_work_is_not_taken_for_a_personal_detail(line):
    assert rule("GB", cv() + f"\n{line}\n", "Personal details").status == "good"


def test_nationality_is_left_out_only_where_the_source_says_so():
    text = cv("Nationality: Examplian\n")

    assert rule("BE", text, "Personal details").items == ["nationality"]
    assert rule("CH", text, "Personal details").status == "good"
    assert "nationality" in rule("CH", text, "Often included").text


def test_photo():
    assert rule("GB", cv(), "Photo", True).status == "improve"
    assert rule("GB", cv(), "Photo", False).status == "good"
    assert "Not checked" in rule("GB", cv(), "Photo", None).text
    assert "your choice" in rule("DE", cv(), "Photo", False).text
    assert value("DE", cv(), False) == value("DE", cv(), True)
    assert "says nothing" in rule("NL", cv(), "Photo").text


def test_consent_line():
    line = "I agree to the processing of my personal data for this application (GDPR)."

    assert rule("PL", cv(), "Consent line").status == "improve"
    assert rule("PL", f"{cv()}\n{line}", "Consent line").status == "good"
    assert value("PL", f"{cv()}\n{line}") > value("PL", cv())


# --- Where a job is --------------------------------------------------------


@pytest.mark.parametrize(
    "job, country",
    [
        ("Data Analyst\nDublin, County Dublin, Ireland (Hybrid)\nWe have offices in London and New York.", "IE"),
        ("BI Developer\nLocation: Bengaluru\n12-18 LPA", "IN"),
        ("Analyst\nBelfast, Northern Ireland", "GB"),
        ("Analyst\nYou must have the right to work in the UK", "GB"),
        ("Data Analyst\nFluent German needed. London based. £45,000", "GB"),
        ("Data Analyst (m/w/d)\nJob location: Berlin, Germany", "DE"),
        ("Data Analyst\nJoin us at our office in Austin, TX. 401(k) match.", "US"),
        ("Data Analyst\nLondon, ON", "CA"),
        ("Data Analyst\nDublin, Ohio", "US"),
        ("Analyst\nSydney, New South Wales", "AU"),
        ("Data Analyst\nAcme, based in Amsterdam, is part of a US group. US clients. US team", "NL"),
    ],
)
def test_country_of_a_job_is_found(job, country):
    assert find_country(job).id == country


@pytest.mark.parametrize(
    "job",
    [
        "Data Analyst\nSQL and Power BI for the IT team. Tell us about you.",
        "Analyst\nOffices in Paris and Madrid",
        "Analyst\nLocation: London or Dublin",
        "",
    ],
)
def test_unclear_country_is_not_guessed(job):
    assert find_country(job) is None


def test_place_from_a_job_page_is_used_but_does_not_change_the_match():
    job = "Data Analyst\nRequirements\nSQL, Excel, Python and Power BI are essential.\n"
    with_place = score(cv(), f"{job}Job location: Cork, Ireland")

    assert with_place.job_country.id == "IE"
    assert with_place.total == score(cv(), job).total
    assert score(cv(), job).job_country is None


def test_codes_become_names():
    assert (country_name("IE"), country_name(" gb "), country_name("Ireland"), country_name("ZZ")) == (
        "Ireland", "United Kingdom", "Ireland", "ZZ",
    )


# --- The panel -------------------------------------------------------------


def test_typing_finds_a_country():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is not installed")
    result = subprocess.run(
        [node, "--test", str(Path(__file__).parent / "countries.test.mjs")],
        capture_output=True, text=True, encoding="utf-8", timeout=60,
    )  # fmt: skip
    assert result.returncode == 0, result.stdout + result.stderr


# --- The route -------------------------------------------------------------


def test_route_scores_for_a_country():
    client = TestClient(app, base_url=f"http://{config.HOST}:{config.PORT}")
    sent = {"cv_text": cv(DETAILS), "country": "IE", "has_picture": True}
    answer = client.post("/score", json=sent).json()

    assert answer["country"]["name"] == "Ireland"
    assert {"id": "IN", "name": "India", "also": ["Bharat"]} in answer["countries"]
    assert client.post("/score", json=sent | {"country": "XX"}).status_code == 422
