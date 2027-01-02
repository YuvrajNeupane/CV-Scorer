"""Check each part of a CV, and say in plain words what is there and what is not.

The checks are advice and do not change the score. They follow fixed rules, so
the same CV always gets the same answers.
"""

import re
from dataclasses import dataclass, field

from server.bullets import Bullet
from server.detect import _EMAIL, _JOB_TITLE, _PHONE, _PROFILE_LINKS, DATE_RANGE, TOP_LINES
from server.detect import heading_name, headings
from server.details import name_bullets
from server.extract import COLUMNS, NO_TEXT, TABLE, TEXT_BOX
from server.openings import repeated_openings

GOOD, IMPROVE, UNKNOWN = "good", "improve", "unknown"

# The panel offers other verbs for the bullets with this problem.
SAME_OPENING = "Start with the same word as other bullets"

FEWEST_SKILLS = 5
# Two pages of A4, which is what UK employers usually expect, hold about this.
MOST_WORDS = 1000
FEWEST_WORDS = 150
# One or two of these phrases are normal, so only more than that is mentioned.
MOST_STOCK_PHRASES = 2


@dataclass
class Check:
    name: str
    status: str
    message: str
    # The same as in details.Finding: what exactly is wrong, and in which bullets.
    items: list[str] = field(default_factory=list)
    bullets: list[int] = field(default_factory=list)
    where: str = ""
    problem: str = ""


def check_cv(
    cv_text: str,
    skills: set[str],
    bullets: list[Bullet],
    layout_warnings: list[str] | None,
    uk_format: bool = True,
) -> list[Check]:
    """Check a CV. The UK format is left out when the user chose a country, which has its own rules."""
    lines = [line.strip() for line in cv_text.splitlines() if line.strip()]
    found = headings(lines)
    return [
        _name(lines),
        _contact(cv_text, lines),
        _sections(found),
        _experience(lines),
        _skills(skills),
        _bullet_openings(bullets),
        _layout(layout_warnings),
        *([_uk_length(cv_text), _uk_personal_details(lines)] if uk_format else []),
        _ai_wording(cv_text, bullets),
    ]


# --- What is in the CV -----------------------------------------------------

_NAME_WORD = r"[^\W\d_][^\W\d_'’.-]*(?:['’.-][^\W\d_]+)*\.?"
_NAME = re.compile(rf"{_NAME_WORD}(?: {_NAME_WORD}){{0,4}}")
_NOT_A_NAME = re.compile(r"curriculum|vitae|resume|résumé|\bcv\b|page|address|email|phone|mobile", re.I)


def _name(lines: list[str]) -> Check:
    for line in lines[:4]:
        # A name can share its line with contact details or a job title.
        first = re.split(r"\s*[|•·,:–—]\s*|\s-\s", line)[0].strip()
        words = first.split()
        if (
            _NAME.fullmatch(first)
            and all(word[0].isupper() for word in words)
            and not heading_name(first)
            and not _JOB_TITLE.search(first)
            and not _NOT_A_NAME.search(first)
        ):
            if len(words) == 1:
                return Check("Name", IMPROVE, f"Only one name was found: {first}. Use your first and last name.")
            return Check("Name", GOOD, f"Found: {first}.")
    return Check("Name", IMPROVE, "No name was found. Put your full name on the first line.")


def _contact(cv_text: str, lines: list[str]) -> Check:
    top = "\n".join(lines[:TOP_LINES])
    parts = {"email": _EMAIL.search(top), "phone number": _PHONE.search(top)}
    missing = [name for name, there in parts.items() if not there]
    links = [name for name, link, word in _PROFILE_LINKS if link.search(cv_text) or word.search(top)]
    if missing:
        return Check("Contact details", IMPROVE, f"Not found near the top: {' or '.join(missing)}.")
    extra = f", {' and '.join(links)}" if links else ". A LinkedIn link is optional but useful"
    return Check("Contact details", GOOD, f"Found: email, phone number{extra}.")


def _sections(found: list[str]) -> Check:
    missing = [name for name in ("Summary", "Experience", "Education", "Skills") if name not in found]
    if missing:
        return Check(
            "Sections",
            IMPROVE,
            "These standard headings were not found. Put each one on a line of its own.",
            items=missing,
        )
    return Check("Sections", GOOD, f"Found: {', '.join(found)}.")


def _experience(lines: list[str]) -> Check:
    section, work = None, []
    for line in lines:
        section = heading_name(line) or section
        if section == "Experience":
            work.append(line)
    ranges = [match[0] for match in DATE_RANGE.finditer("\n".join(work))]
    if not ranges:
        return Check(
            "Experience", IMPROVE, "No job dates were found. Give each job a start and end date."
        )
    ends = [_end_year(text) for text in ranges]
    dates = f"{len(ranges)} job date{'s' if len(ranges) > 1 else ''} found"
    if ends != sorted(ends, reverse=True):
        late = next(i for i in range(1, len(ends)) if ends[i] > ends[i - 1])
        order = f"“{ranges[late]}” comes after “{ranges[late - 1]}”"
        return Check("Experience", IMPROVE, f"{dates}, but {order}. Put your most recent job first.")
    return Check("Experience", GOOD, f"{dates}, with the most recent first.")


def _end_year(dates: str) -> int:
    years = re.findall(r"(?:19|20)\d\d", dates)
    is_current = re.search(r"(?:present|current|now|ongoing|today|date)$", dates, re.I)
    return 9999 if is_current or not years else int(years[-1])


def _skills(skills: set[str]) -> Check:
    if len(skills) < FEWEST_SKILLS:
        names = f": {', '.join(sorted(skills))}" if skills else ""
        return Check(
            "Skills and tools",
            IMPROVE,
            f"Only {len(skills)} known skills were found{names}. Name the tools you really use.",
        )
    return Check(
        "Skills and tools", GOOD, f"{len(skills)} found: {', '.join(sorted(skills, key=str.lower))}."
    )


def _bullet_openings(bullets: list[Bullet]) -> Check:
    name = "Bullet openings"
    if not bullets:
        return Check(name, IMPROVE, "No bullet points about your work were found.")
    if repeated := repeated_openings(bullets):
        listed = ", ".join(f"“{word.capitalize()}” ({len(where)} times)" for word, where in repeated.items())
        places = sorted(i for where in repeated.values() for i in where)
        return Check(
            name,
            IMPROVE,
            f"Many bullets start the same way: {listed}. Select Improve to choose other verbs.",
            items=[
                f"“{word.capitalize()}”: {name_bullets(where, 0).lower()}"
                for word, where in repeated.items()
            ],
            bullets=places,
            where=name_bullets(places, len(bullets)),
            problem=SAME_OPENING,
        )
    return Check(name, GOOD, "Your bullets start in different ways.")


# --- Format ----------------------------------------------------------------


def _layout(codes: list[str] | None) -> Check:
    name = "ATS layout"
    if codes is None:
        return Check(name, UNKNOWN, "Not checked, because only text was given.")
    problems = {
        NO_TEXT: "no readable text",
        COLUMNS: "columns",
        TABLE: "a table",
        TEXT_BOX: "text boxes",
    }
    found = [text for code, text in problems.items() if code in codes]
    if found:
        return Check(name, IMPROVE, f"Found {', '.join(found)}, which some ATS software misreads.")
    return Check(name, GOOD, "No columns, tables or text boxes were found.")


def _uk_length(cv_text: str) -> Check:
    words = len(cv_text.split())
    name = "UK format: length"
    if words > MOST_WORDS:
        return Check(
            name,
            IMPROVE,
            f"About {words:,} words. UK employers usually expect two pages at most, "
            f"so cut about {words - MOST_WORDS:,} words.",
        )
    if words < FEWEST_WORDS:
        return Check(name, IMPROVE, f"Only about {words} words, which is short even for one page.")
    return Check(name, GOOD, f"About {words:,} words, which should fit on two pages.")


_PERSONAL = {
    "date of birth": r"date of birth|d\.?o\.?b\.?\b|birth ?date",
    "age": r"age\s*:",
    "marital status": r"marital status|married\b|single$",
    "nationality": r"nationality",
    "religion": r"religion",
    "gender": r"gender|sex\s*:",
    "National Insurance number": r"national insurance|ni number",
    "passport number": r"passport (?:no|number)",
}


def _uk_personal_details(lines: list[str]) -> Check:
    name = "UK format: personal details"
    found = [
        detail
        for detail, pattern in _PERSONAL.items()
        if any(re.match(pattern, line.lstrip("• "), re.I) for line in lines)
    ]
    if found:
        return Check(name, IMPROVE, "UK CVs leave these out.", items=found)
    return Check(name, GOOD, "No age, date of birth or similar details were found. Photos are not checked.")


# --- Wording ---------------------------------------------------------------

_STOCK_PHRASES = re.compile(
    r"\b(?:leverag(?:e|es|ed|ing)|seamless(?:ly)?|spearhead(?:s|ed|ing)?|cutting[- ]edge|"
    r"state[- ]of[- ]the[- ]art|results[- ](?:driven|oriented)|proven track record|"
    r"passionate about|synerg(?:y|ies|istic)|delv(?:e|es|ed|ing)|fast[- ]paced|holistic(?:ally)?|"
    r"meticulous(?:ly)?|adept (?:at|in)|transformative|robust|dynamic (?:professional|individual|team)|"
    r"strong understanding of|innovative solutions|utili[sz](?:e|es|ed|ing)|game[- ]chang(?:er|ing)|"
    r"fostering|demonstrated ability|highly motivated)\b",
    re.I,
)


def _ai_wording(cv_text: str, bullets: list[Bullet]) -> Check:
    """List stock phrases. Who wrote a text cannot be proved, so never claim it."""
    name = "AI-sounding wording"
    found = [" ".join(match[0].lower().split()) for match in _STOCK_PHRASES.finditer(cv_text)]
    if len(found) > MOST_STOCK_PHRASES:
        items, places = [], []
        for phrase in dict.fromkeys(found):
            inside = [i for i, bullet in enumerate(bullets) if phrase in " ".join(bullet.text.lower().split())]
            places += inside
            items.append(f"“{phrase}”" + (f": {name_bullets(inside, 0).lower()}" if inside else ""))
        places = sorted(set(places))
        return Check(
            name,
            IMPROVE,
            f"{len(found)} stock phrases found. They are common in AI-written CVs, but people use "
            "them too. Say it in your own words.",
            items=items,
            bullets=places,
            where=name_bullets(places, len(bullets)),
            problem="Stock phrases" if places else "",
        )
    return Check(
        name, GOOD, "Few or no stock phrases. This cannot prove who wrote a CV, and nor can any tool."
    )
