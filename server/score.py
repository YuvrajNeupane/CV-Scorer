"""Work out the score for a CV.

Scores come from rules and a fixed model, so the same input always gives the
same score. This is our own estimate, not any employer's real ATS score.

To score a file, with or without a job description:
    python -m server.score private/my-cv.pdf private/job.txt
"""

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
from server.keywords import closest_profile, find_skills, profiles, read_job, share_found

# Below this many known skills, a job description says too little to rely on.
FEWEST_SKILLS = 4
# Nobody has every skill in a profile, so this share of it earns full marks.
FULL_MARKS_SHARE = 0.6

# Points out of 100 for the ATS format.
READABLE_POINTS = 40
HEADING_POINTS = 10  # for each group below
LAYOUT_POINTS = 30
_HEADING_GROUPS = [("Experience", "Projects"), ("Education", "Certifications"), ("Skills",)]
_LAYOUT_COST = {COLUMNS: 15, TABLE: 10, TEXT_BOX: 10}
_READING_COST = {NO_TEXT: 20, UNREADABLE_CHARACTERS: 20}


class ScoreError(Exception):
    """The input cannot be scored. The message is safe to show to the user."""


@dataclass
class Skill:
    name: str
    required: bool


@dataclass
class Score:
    total: int
    label: str
    sub_scores: dict[str, int | None]
    profile: dict[str, str] | None
    profiles: list[dict[str, str]]  # all that can be chosen without a job description
    found_skills: list[Skill]
    missing_skills: list[Skill]
    bullets: list[Bullet]
    grammar_issues: list[grammar.Issue]
    checks: list[Check]  # advice about each part of the CV, not part of the score
    warnings: list[dict[str, str]] = field(default_factory=list)
    unavailable: list[dict[str, str]] = field(default_factory=list)


def score(
    cv_text: str,
    job_description: str = "",
    profile_id: str | None = None,
    layout_warnings: list[str] | None = None,
) -> Score:
    """Score a CV against a job description, or else against a profile.

    The layout warnings are the codes from extract(). None means that the
    layout is unknown, because only text was given.
    """
    if not cv_text.strip():
        raise ScoreError("There is no text to score.")
    if profile_id is not None and profile_id not in profiles():
        raise ScoreError("That profile does not exist.")

    found = find_skills(cv_text)
    warnings: list[dict[str, str]] = []
    unavailable: list[dict[str, str]] = []

    profile = None
    if job_description.strip():
        label = "Score against this job description"
        job = read_job(job_description)
        wanted = {name: True for name in job.required} | {name: False for name in job.preferred}
        work = job.text
        skills = share_found(wanted, found)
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
        if profile_id:
            profile, is_close = profiles()[profile_id], True
        else:
            profile, is_close = closest_profile(cv_text, found)
        wanted = dict(profile.skills)
        work = "\n".join(profile.typical_work)
        skills = min(1.0, share_found(wanted, found) / FULL_MARKS_SHARE)
        warnings.append(
            _note(
                "general_score",
                "There is no job description, so this is less reliable than a score against a real job.",
            )
        )

        if not is_close:
            warnings.append(
                _note(
                    "no_close_profile",
                    "This CV does not closely match any of our profiles, so the job match says "
                    "little. Add a job description for a useful score.",
                )
            )

    similar = meaning.similarity(cv_text, work)
    if similar is None:
        unavailable.append(
            _note(
                "meaning",
                "The meaning-match model is not installed, so the job match uses skills only. "
                "Run: python scripts/download_model.py",
            )
        )

    issues = grammar.check(cv_text)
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

    parts = {
        "job_match": _job_match(skills if wanted else None, similar),
        "writing": 100 * sum(b.score for b in bullets) / (MAX_SCORE * len(bullets)) if bullets else 0,
        "ats_format": _ats_format(cv_text, layout_warnings),
        "grammar": None if issues is None else grammar.score(cv_text, issues),
    }
    ordered = [
        Skill(name, required) for name, required in sorted(wanted.items(), key=lambda s: (not s[1], s[0]))
    ]
    return Score(
        total=_total(parts),
        label=label,
        sub_scores={name: None if part is None else _round(part) for name, part in parts.items()},
        profile={"id": profile.id, "name": profile.name} if profile else None,
        profiles=[{"id": choice.id, "name": choice.name} for choice in profiles().values()],
        found_skills=[skill for skill in ordered if skill.name in found],
        missing_skills=[skill for skill in ordered if skill.name not in found],
        bullets=bullets,
        grammar_issues=issues or [],
        checks=check_cv(cv_text, found, bullets, layout_warnings),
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


def _ats_format(cv_text: str, layout_warnings: list[str] | None) -> float:
    present = set(headings(cv_text.splitlines()))
    codes = set(layout_warnings or [])
    readable = max(0, READABLE_POINTS - sum(_READING_COST.get(code, 0) for code in codes))
    earned = readable + sum(HEADING_POINTS for group in _HEADING_GROUPS if present & set(group))
    possible = READABLE_POINTS + HEADING_POINTS * len(_HEADING_GROUPS)
    if layout_warnings is not None:
        earned += max(0, LAYOUT_POINTS - sum(_LAYOUT_COST.get(code, 0) for code in codes))
        possible += LAYOUT_POINTS
    return 100 * earned / possible


def _total(parts: dict[str, float | None]) -> int:
    return _round(_weighted([(parts[name], weight) for name, weight in config.WEIGHTS.items()]) or 0)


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
        print(f"Compared with: {result.profile['name']}")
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
