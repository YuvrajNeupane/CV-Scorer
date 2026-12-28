import pytest

from server.bullets import find_bullets, score_bullet


def points(text):
    return [check.points for check in score_bullet(text).checks]


def test_strong_bullet_gets_full_marks():
    text = "Cut report preparation time by 40% by automating the monthly data checks."

    assert score_bullet(text).score == 10


def test_weak_bullet_gets_none():
    assert score_bullet("Responsible for making reports.").score == 0


def test_checks_add_up_to_ten():
    assert sum(check.out_of for check in score_bullet("Built reports").checks) == 10


@pytest.mark.parametrize(
    "start", ["Managed", "Manage", "Managing", "Successfully managed", "I managed", "Planned", "Led", "Applied"]
)
def test_strong_verbs_in_any_form(start):
    expected = 0 if start == "Applied" else 2  # "apply" is not in the list

    assert points(f"{start} the team")[0] == expected


@pytest.mark.parametrize(
    "text",
    ["Saved £2,000", "Led 6 people", "Trained twelve starters", "Raised sales 15%", "Handled 1.5k calls"],
)
def test_real_numbers_count(text):
    assert points(text)[3] == 2


@pytest.mark.parametrize(
    "text",
    [
        "Reduced time by [add your number]",
        "Saved [10] hours",
        "Installed Windows 11 and Microsoft 365",
        "Joined in 2019",
        "Offered 24/7 cover",
        "Applied Java 11 and Java 17 features",
        "Stored files in S3",
    ],
)
def test_placeholders_names_and_years_are_not_numbers(text):
    assert points(text)[3] == 0


@pytest.mark.parametrize(("count", "expected"), [(9, 0), (10, 1), (28, 1), (29, 0)])
def test_length(count, expected):
    assert points(" ".join(["word"] * count))[4] == expected


def test_bullets_split_over_lines_are_joined():
    text = (
        "Experience\n"
        "• Built weekly sales reports in Excel and Power BI for regional\n"
        "managers, replacing a manual process that took two days.\n"
        "• Checked the monthly data before it was sent to the team at\n"
        "Northwind Example and its partners\n"
        "• Ran training\n"
        "Junior Analyst, Contoso Example plc Jan 2017 – Jun 2019\n"
    )

    assert find_bullets(text) == [
        "Built weekly sales reports in Excel and Power BI for regional managers, "
        "replacing a manual process that took two days.",
        "Checked the monthly data before it was sent to the team at Northwind Example and its partners",
        "Ran training",
    ]


def test_lists_of_skills_are_not_bullets_about_work():
    text = "Skills\n• Python\n• SQL\nExperience\n• Built reports\nInterests\n• Chess"

    assert find_bullets(text) == ["Built reports"]


def test_sentences_are_used_when_there_are_no_bullets():
    text = (
        "Profile\nI am a chef who likes busy kitchens.\nWork History\n"
        "Head Chef at The Pretend Arms\nApril 2018 – now\nI run a kitchen of six people."
    )

    assert find_bullets(text) == ["I run a kitchen of six people."]
