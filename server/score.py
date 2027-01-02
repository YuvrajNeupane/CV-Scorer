"""Work out the score for a CV.

Scores come from rules and a fixed model, so the same input always gives the
same score. This is our own estimate, not any employer's real ATS score.

To score a file, with or without a job description:
    python -m server.score private/my-cv.pdf private/job.txt
"""

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from server import config, grammar, meaning, rewrite
from server.bullets import MAX_SCORE, Bullet, find_bullets, score_bullet
from server.detect import headings
from server.checks import Check, check_cv
from server.extract import (
    COLUMNS,
    NO_TEXT,
    TABLE,
    TEXT_BOX,
    UNREADABLE_CHARACTERS,
    ExtractError,
    extract,
)
from server.countries import Advice, JobCountry, countries, find_country, judge
from server.details import DESCRIBED, Finding, Part, Reasons, Task, grammar_reasons, make_parts
from server.details import match_reasons
from server.details import summary, writing_reasons
from server.keywords import PREFERRED_WEIGHT, REQUIRED_WEIGHT, Keyword, Profile, find_skills
from server.keywords import job_asks, job_title, other_words, profiles, read_job, share_found, title_in
from server.roles import likely_field, likely_roles

# Below this many known skills, a job description says too little to rely on.
FEWEST_SKILLS = 4
# Nobody has every skill in a profile, so this share of it earns full marks.
FULL_MARKS_SHARE = 0.6
# Only roles with at least this fit, in percent, are shown. If there is none,
# the best one is shown with a note. CvPanel.tsx uses the same number.
STRONG_FIT = 70
MOST_ROLES = 5

# Points out of 100 for the ATS format.
READABLE_POINTS = 40
HEADING_POINTS = 10  # for each group below
LAYOUT_POINTS = 30
_HEADING_GROUPS = [("Experience", "Projects"), ("Education", "Certifications"), ("Skills",)]
_LAYOUT_COST = {COLUMNS: 15, TABLE: 10, TEXT_BOX: 10}
_READING_COST = {NO_TEXT: 20, UNREADABLE_CHARACTERS: 20}
# What to say about each problem, if extract() did not say more.
_PROBLEMS = {
    COLUMNS: ("The CV has columns", "Use one column, because some ATS software mixes columns together."),
    TABLE: ("The CV has a table", "Use plain lines, because some ATS software cannot read tables."),
    TEXT_BOX: ("The CV has text boxes", "Use plain lines, because some ATS software skips text boxes."),
    NO_TEXT: ("Some pages have no readable text", "Save the CV again from Word as a PDF."),
    UNREADABLE_CHARACTERS: ("Some characters cannot be read", "Save the CV again from Word as a PDF."),
}


# The panel adds this line when a job page says where the job is.
_JOB_PLACE = re.compile(r"^Job location: .*\n?", re.M)


class ScoreError(Exception):
    """The input cannot be scored. The message is safe to show to the user."""


@dataclass
class Skill:
    name: str
    required: bool


@dataclass
class Role:
    id: str
    name: str
    field: str
    fit: int  # percent
    title: str  # the job title in the CV that counts as this role, or nothing


@dataclass
class Score:
    total: int  # the points of all parts together
    label: str
    parts: list[Part]
    findings: list[Finding]  # the details that matter most
    roles: list[Role]  # the roles that fit well, best first, or none with a job description
    field: str  # the field that the CV seems to be in, or nothing with a job description
    job_title: str | None
    keywords: list[Keyword]  # what the CV and the job say in different words
    sub_scores: dict[str, int | None]
    profile: Role | None  # the one that this score is for
    profiles: list[dict[str, str]]  # all that can be chosen without a job description
    found_skills: list[Skill]
    missing_skills: list[Skill]
    bullets: list[Bullet]
    grammar_issues: list[grammar.Issue]
    checks: list[Check]  # advice about each part of the CV, not part of the score
    country: Advice | None  # the custom of the country that the user chose
    countries: list[dict]  # all that can be chosen
    job_country: JobCountry | None  # where the job seems to be, if that is clear
    warnings: list[dict[str, str]] = field(default_factory=list)
    unavailable: list[dict[str, str]] = field(default_factory=list)


def score(
    cv_text: str,
    job_description: str = "",
    profile_id: str | None = None,
    layout_warnings: list[str] | None = None,
    layout_messages: dict[str, str] | None = None,
    country_id: str | None = None,
    has_picture: bool | None = None,
) -> Score:
    """Score a CV against a job description, or else against a profile.

    The layout warnings are the codes from extract(). None means that the
    layout is unknown, because only text was given. The layout messages, by
    code, say more about each one, such as the page.

    With a country, its custom is one more part of the score. Without one, the
    score has no such part.
    """
    if not cv_text.strip():
        raise ScoreError("There is no text to score.")
    if profile_id is not None and profile_id not in profiles():
        raise ScoreError("That profile does not exist.")
    if country_id is not None and country_id not in countries():
        raise ScoreError("That country is not in the list.")
    country = countries()[country_id] if country_id else None

    found = find_skills(cv_text)
    warnings: list[dict[str, str]] = []
    unavailable: list[dict[str, str]] = []

    profile = None
    roles: list[Role] = []
    field = ""
    chosen = None
    title = None
    keywords: list[Keyword] = []
    job_country = None
    if job_description.strip():
        job_country = find_country(job_description)
        # The place says nothing about the work.
        job_description = _JOB_PLACE.sub("", job_description)
        label = "Score against this job description"
        title = job_title(job_description)
        job = read_job(job_description)
        wanted = {name: True for name in job.required} | {name: False for name in job.preferred}
        work = job.text
        # A short line is probably a heading or the name of the employer.
        sentences = [line for line in work.splitlines() if len(line.split()) >= 5]
        asked = ["\n".join(job_asks(work)), "\n".join(sentences)]
        keywords = other_words(cv_text, work)
        skills = share_found(wanted, found) if wanted else None
        similar = meaning.similarity(cv_text, work)
        if len(wanted) < FEWEST_SKILLS:
            warnings.append(
                _note(
                    "few_skills",
                    f"Only {len(wanted)} known skills were found in this job description, "
                    "so the job match is less reliable.",
                )
            )
    else:
        label = "General score"
        roles = _roles(cv_text, found)
        field = likely_field(cv_text)
        profile = profiles()[profile_id or roles[0].id]
        chosen = _role(profile, cv_text, found)
        wanted = dict(profile.skills)
        asked = ["\n".join(profile.typical_work)]
        skills, similar = _profile_match(profile, cv_text, found)
        warnings.append(
            _note(
                "general_score",
                "There is no job description, so this is less reliable than a score against a real job.",
            )
        )
        if roles[0].fit < STRONG_FIT:
            warnings.append(
                _note(
                    "no_strong_role",
                    f"This CV is not a strong fit for any of the {len(profiles())} roles that this tool "
                    f"knows yet. A strong fit is {STRONG_FIT}% or more. A real job description gives a "
                    "more useful score.",
                )
            )

    if similar is None:
        unavailable.append(
            _note(
                "meaning",
                "The meaning-match model is not installed, so the job match uses skills only. "
                "Run: python scripts/download_model.py",
            )
        )

    issues = grammar.check(cv_text, country.english if country else "en-GB")
    if issues is None:
        unavailable.append(
            _note(
                "grammar",
                "The grammar checker is not running, so grammar is not part of the score."
                if grammar.languagetool.is_installed()
                else "The grammar checker is not installed, so grammar is not part of the score. "
                "Run: python scripts/download_languagetool.py",
            )
        )

    if rewrite.status() == "not installed":
        unavailable.append(
            _note(
                "rewrites",
                "Suggested rewrites are not installed. Run: python scripts/download_ollama.py",
            )
        )

    bullets = [score_bullet(text) for text in find_bullets(cv_text)]
    if not bullets:
        warnings.append(_note("no_bullets", "No bullet points about your work were found."))
    if layout_warnings is None:
        warnings.append(
            _note("layout_unknown", "The layout was not checked, because only text was given.")
        )

    ats_reasons = _ats_reasons(cv_text, layout_warnings, layout_messages or {}, bullets)
    values = {
        "job_match": _job_match(skills, similar),
        "writing": 100 * sum(b.score for b in bullets) / (MAX_SCORE * len(bullets)) if bullets else 0,
        "ats_format": _ats_format(ats_reasons),
        "grammar": None if issues is None else grammar.score(cv_text, issues),
    }
    reasons = {
        "job_match": match_reasons(
            wanted,
            found,
            (REQUIRED_WEIGHT, PREFERRED_WEIGHT),
            skills,
            similar,
            config.SKILLS_SHARE,
            config.MEANING_SHARE,
            is_job=profile is None,
            tasks=[] if similar is None else _tasks(cv_text, asked, bullets),
            bullet_count=len(bullets),
        ),
        "writing": writing_reasons(bullets),
        "ats_format": ats_reasons,
        "grammar": grammar_reasons(values["grammar"] or 0, issues or [], bullets),
    }
    weights = dict(config.WEIGHTS)
    advice = None
    if country:
        weights["country"] = config.COUNTRY_WEIGHT
        reasons["country"], values["country"], advice = judge(country, cv_text, has_picture)
    names = {
        "job_match": "Role match" if profile else "Job match",
        "writing": "Writing",
        "ats_format": "ATS format",
        "grammar": "Grammar",
        "country": "Country",
    }
    parts = make_parts(
        {names[part]: (values[part], weight, reasons[part]) for part, weight in weights.items()}
    )
    ordered = [
        Skill(name, required) for name, required in sorted(wanted.items(), key=lambda s: (not s[1], s[0]))
    ]
    return Score(
        total=sum(part.score for part in parts),
        label=label,
        parts=parts,
        findings=summary(parts),
        roles=roles,
        field=field,
        job_title=title,
        keywords=keywords,
        sub_scores={name: None if value is None else _round(value) for name, value in values.items()},
        profile=chosen,
        profiles=[
            {"id": choice.id, "name": choice.name, "field": choice.field} for choice in profiles().values()
        ],
        found_skills=[skill for skill in ordered if skill.name in found],
        missing_skills=[skill for skill in ordered if skill.name not in found],
        bullets=bullets,
        grammar_issues=issues or [],
        checks=check_cv(cv_text, found, bullets, layout_warnings, uk_format=country is None),
        country=advice,
        countries=[
            {"id": choice.id, "name": choice.name, "also": choice.also} for choice in countries().values()
        ],
        job_country=job_country,
        warnings=warnings,
        unavailable=unavailable,
    )


def _note(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _round(value: float) -> int:
    return int(value + 0.5)


def _weighted(parts: list[tuple[float | None, float]]) -> float | None:
    """Average the parts by weight, leaving out any that are not available."""
    available = [(value, weight) for value, weight in parts if value is not None]
    weight = sum(weight for _, weight in available)
    return sum(value * weight for value, weight in available) / weight if weight else None


def _job_match(skills: float | None, similar: float | None) -> float | None:
    share = _weighted([(skills, config.SKILLS_SHARE), (similar, config.MEANING_SHARE)])
    return None if share is None else 100 * share


def _profile_match(
    profile: Profile, cv_text: str, found: set[str]
) -> tuple[float, float | None]:
    """Return the share of skills and of meaning that match a profile."""
    skills = min(1.0, share_found(profile.skills, found) / FULL_MARKS_SHARE)
    return skills, meaning.similarity(cv_text, "\n".join(profile.typical_work))


def _roles(cv_text: str, found: set[str]) -> list[Role]:
    """Return the roles that fit a CV well, best first, or else only the closest one."""
    roles = [_role(profile, cv_text, found) for profile in likely_roles(cv_text)]
    # A job title, and then the name, decides between equal fits.
    roles.sort(key=lambda role: (-role.fit, not role.title, role.id))
    return [role for role in roles if role.fit >= STRONG_FIT][:MOST_ROLES] or roles[:1]


def _role(profile: Profile, cv_text: str, found: set[str]) -> Role:
    fit = _round(_job_match(*_profile_match(profile, cv_text, found)))
    return Role(profile.id, profile.name, profile.field, fit, title_in(profile, cv_text))


def _tasks(cv_text: str, asked: list[str], bullets: list[Bullet]) -> list[Task]:
    """Say how well the CV describes each thing that is asked for.

    The first text with something that the CV lacks is used, because the other
    lines of a job description also count towards the score.
    """
    tasks: list[Task] = []
    for text in asked:
        tasks = []
        for wanted, closeness, line in meaning.closest_lines(cv_text, text):
            line = line.lstrip("•-–—* ")
            # A PDF can split a bullet over several lines.
            bullet = next((i for i, bullet in enumerate(bullets) if line and line in bullet.text), None)
            tasks.append(Task(wanted, closeness, bullet))
        if any(task.closeness < DESCRIBED for task in tasks):
            break
    return tasks


def _ats_reasons(
    cv_text: str, layout_warnings: list[str] | None, messages: dict[str, str], bullets: list[Bullet]
) -> Reasons:
    """List what earns and loses points for the format."""
    present = set(headings(cv_text.splitlines()))
    codes = set(layout_warnings or [])
    reasons = Reasons()

    def take(costs: dict[str, int], most: int, title: str) -> None:
        lost = {code: cost for code, cost in costs.items() if code in codes}
        left = max(0, most - sum(lost.values()))
        reasons.earn(title, left)
        for code, cost in lost.items():
            title, advice = _PROBLEMS[code]
            reasons.lose(
                title,
                (most - left) * cost / sum(lost.values()),
                messages.get(code, advice),
                bullets=unreadable if code == UNREADABLE_CHARACTERS else [],
                out_of=len(bullets),
                problem=title,
            )

    unreadable = [i for i, bullet in enumerate(bullets) if "\N{REPLACEMENT CHARACTER}" in bullet.text]
    take(_READING_COST, READABLE_POINTS, "The text can be read")
    for group in _HEADING_GROUPS:
        there = [name for name in group if name in present]
        if there:
            reasons.earn(f"{' and '.join(there)} heading{'s' if len(there) > 1 else ''} found", HEADING_POINTS)
        else:
            reasons.lose(
                f"No {' or '.join(group)} heading",
                HEADING_POINTS,
                f"Put “{group[0]}” on a line of its own above that part. ATS software looks for the usual names.",
            )
    if layout_warnings is not None:
        take(_LAYOUT_COST, LAYOUT_POINTS, "The layout is simple")
    return reasons


def _ats_format(reasons: Reasons) -> float:
    earned, lost = (sum(share for share, _ in items) for items in (reasons.earned, reasons.lost))
    return 100 * earned / (earned + lost)


# --- Scoring a file by hand ------------------------------------------------


def _read(path: Path) -> tuple[str, list[str] | None]:
    if path.suffix.lower() == ".txt":
        return path.read_text(encoding="utf-8-sig", errors="replace"), None
    result = extract(path.read_bytes())
    return result.text, [warning["code"] for warning in result.warnings]


def _main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) not in (2, 3):
        print("Usage: python -m server.score <your CV> [job description]")
        return 2
    try:
        cv_text, layout = _read(Path(sys.argv[1]))
        job = _read(Path(sys.argv[2]))[0] if len(sys.argv) == 3 else ""
        result = score(cv_text, job, layout_warnings=layout)
    except OSError as error:
        print(f"Could not open the file: {error.strerror}")
        return 1
    except (ExtractError, ScoreError) as error:
        print(error)
        return 1

    print(f"{result.label}: {result.total} out of 100")
    print("This is our own estimate, not any employer's real ATS score.")
    if result.profile:
        print(f"Compared with: {result.profile.name}")
    print()
    for name, value in result.sub_scores.items():
        title = {"ats_format": "ATS format"}.get(name, name.replace("_", " ").capitalize())
        print(f"  {title:12}{'not available' if value is None else value}")
    for title, required in (("Missing required", True), ("Missing preferred", False)):
        names = [skill.name for skill in result.missing_skills if skill.required == required]
        if names:
            print(f"\n{title} skills: {', '.join(names)}")
    if result.missing_skills:
        print("Only add a skill if you really have it.")
    print("\nFull CV check:")
    for check in result.checks:
        mark = {"good": "OK", "improve": "!!"}.get(check.status, "??")
        print(f"  {mark} {check.name}: {check.message}")
    print("\nBullet points:")
    for bullet in result.bullets:
        print(f"  {bullet.score:2}/10  {bullet.text}")
        lost = [check.name for check in bullet.checks if check.points < check.out_of]
        if lost:
            print(f"         Could improve: {'; '.join(lost)}")
    if result.grammar_issues:
        print("\nSpelling and grammar:")
    for issue in result.grammar_issues:
        better = f" Try: {', '.join(issue.suggestions)}." if issue.suggestions else ""
        print(f'  "{issue.text}" in: {issue.line}')
        print(f"         {issue.message}{better}")
    print("\nNotes:")
    for note in result.warnings + result.unavailable:
        print(f"  - {note['message']}")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
