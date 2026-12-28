"""Find the bullet points in a CV and score each one out of 10."""

import re
from dataclasses import dataclass

from server.detect import DATE_RANGE, heading_name

MAX_SCORE = 10

# Bullets under these headings are lists, such as "• Python", not achievements.
_LIST_SECTIONS = {"Skills", "Education", "Certifications", "Other"}
_OTHER_HEADING = re.compile(
    r"(?:languages?|interests|hobbies|hobbies and interests|references?|contact|contact details|"
    r"training|courses|awards|publications|memberships)",
    re.I,
)
_ACHIEVEMENTS = re.compile(r"(?:key |selected |main )?(?:achievements|accomplishments|highlights)", re.I)
_BULLET = re.compile(r"^(?:•|[-*–—](?=\s))\s*")

# No page fits more characters than this on a line, so longer lines come from
# Word, where a bullet is never split.
_WIDEST_PAGE = 140


@dataclass
class Check:
    name: str
    points: int
    out_of: int


@dataclass
class Bullet:
    text: str
    score: int
    checks: list[Check]


# --- Finding bullets -------------------------------------------------------


def find_bullets(cv_text: str) -> list[str]:
    """Return the bullets about work, joining those split over several lines."""
    # An empty line ends a bullet. extract() leaves one where Word starts a new paragraph.
    lines = [line.strip() for line in cv_text.splitlines()]
    marked = [line for line in lines if _BULLET.match(line)]
    width = max(map(len, marked), default=0)

    bullets: list[str] = []
    unmarked: list[str] = []  # used only when the CV has no bullets at all
    section = None
    previous = None  # the last line of the bullet being read
    for i, line in enumerate(lines):
        if not line:
            previous = None
            continue
        following = next(filter(None, lines[i + 1 :]), "")
        name = _section(line)
        if name:
            section, previous = name, None
        elif match := _BULLET.match(line):
            previous = None
            if section not in _LIST_SECTIONS:
                bullets.append(line[match.end() :])
                previous = line
        elif previous and _continues(previous, line, width):
            bullets[-1] += f" {line}"
            previous = line
        else:
            previous = None
            # A line just above a date range is a job title or an employer.
            is_title = DATE_RANGE.search(following)
            if section in ("Experience", "Projects") and _is_sentence(line) and not is_title:
                unmarked.append(line)
    return [bullet for bullet in (bullets or unmarked) if bullet.strip()]


def join_lines(cv_text: str) -> list[str]:
    """Return the lines of a CV, joining sentences that a PDF split up."""
    lines = [line.strip() for line in cv_text.splitlines()]
    width = max(map(len, lines), default=0)
    joined: list[str] = []
    previous = None  # the last line, if it could carry on
    for line in lines:
        if not line:
            previous = None
            continue
        if previous and not _BULLET.match(line) and not _section(line) and _continues(previous, line, width):
            joined[-1] += f" {line}"
        else:
            joined.append(line)
        # A short line, such as a skill or a job title, is complete.
        previous = line if len(line) >= 0.6 * width and not _section(line) else None
    return joined


def _section(line: str) -> str | None:
    if _BULLET.match(line):
        return None
    if _OTHER_HEADING.fullmatch(line.rstrip(":")):
        return "Other"
    if _ACHIEVEMENTS.fullmatch(line.rstrip(":")):
        return "Experience"
    return heading_name(line)


def _continues(previous: str, line: str, width: int) -> bool:
    """Tell whether a line carries on from the one before, as in a PDF."""
    if width > _WIDEST_PAGE or DATE_RANGE.search(line):
        return False
    if line[0].islower():
        return True
    if previous.endswith((".", "!", "?")):
        return False
    # The first word would not have fitted on the line before.
    return len(previous) + 1 + len(line.split()[0]) >= 0.9 * width and width >= 50


def looks_like_bullet(line: str, following: str) -> bool:
    """Tell whether a line after a bullet is one too, although it lost its mark when it was pasted."""
    words = _words(line)
    if len(words) < 4 or "|" in line or _section(line):
        return False
    if DATE_RANGE.search(line) or DATE_RANGE.search(following):
        return False  # a job title or an employer
    first = words[0].lower()
    if first.endswith("ing") and words[1][0].isupper():
        return False  # "Managing Director"
    is_done = first.endswith(("ed", "ing")) or first in _IRREGULAR or first in ("dealt", "gave", "took", "made", "kept")
    return line[0].isupper() and bool(is_done or _WEAK.match(line))


def _is_sentence(line: str) -> bool:
    return len(line.split()) >= 5 and not DATE_RANGE.search(line)


# --- Scoring a bullet ------------------------------------------------------

_STRONG_VERBS = set(
    """
    accelerate achieve adapt administer advise analyse analyze answer arrange assemble assess
    assign audit automate balance book budget calculate care chair check clean close coach collate
    collect communicate compile complete conduct configure consolidate construct control convert
    convince cook coordinate create cut decrease define deliver demonstrate deploy design detect
    develop devise diagnose direct double draft earn edit eliminate enable encourage engineer
    enhance enforce ensure establish evaluate exceed execute expand explain extract facilitate
    file fix forecast form formulate found gather generate grow guide halve host identify implement
    improve increase influence initiate inspect inspire install instruct integrate interpret
    interview introduce investigate launch lead lower maintain manage market measure mentor merge
    migrate minimise minimize model monitor motivate negotiate open operate optimise optimize order
    organise organize outperform overhaul oversee pack perform persuade pick pilot pioneer plan
    prepare present prevent prioritise prioritize process procure produce program promote propose
    provide publish raise rebuild recommend reconcile record recover recruit redesign reduce refine
    reorganise reorganize repair replace report represent research resolve restock restore
    restructure review revise run save schedule secure select sell serve set shape ship simplify
    solve spearhead standardise standardize start streamline strengthen supervise supply survey
    teach test track train transform translate triple troubleshoot uncover update upgrade validate
    verify win write
    """.split()
)
_IRREGULAR = {
    "built": "construct", "led": "lead", "ran": "run", "won": "win", "wrote": "write",
    "taught": "teach", "grew": "grow", "drove": "lead", "drive": "lead", "build": "construct",
    "oversaw": "oversee", "sold": "sell", "rebuilt": "rebuild", "began": "start",
}  # fmt: skip
RESULT_VERBS = set(
    """
    accelerate achieve cut decrease double eliminate exceed grow halve improve increase lower
    minimise minimize outperform raise reduce save streamline triple win
    """.split()
)
_RESULT = re.compile(
    r"\b(?:(?:reduc|increas|improv|sav|cutt|rais|boost|lower|grow|eliminat|prevent|enabl|"
    r"achiev|halv|doubl|speed)\w*ing|"
    r"result(?:ed|ing) in|leading to|led to|so that|so|which (?:cut|reduced|increased|improved|"
    r"saved|raised|led|helped|allowed|made)|in order to|"
    r"to (?:improve|increase|reduce|cut|save|raise|boost|ensure|help|support|make|meet|keep|"
    r"prevent|avoid|enable|allow|speed|identify|inform|track|protect|encourage|give|provide|"
    r"maintain|achieve|deliver|show|win|grow|simplify|find))\b"
    r"|, (?:\w+ly )?(?:allow|help|free|generat|winn|keep|mak|bring|giv|replac|ensur)\w*ing\b"
    r"|\bby (?:over |around |about |nearly |up to |more than )?[£$€]?\d",
    re.I,
)
_WEAK = re.compile(
    r"\b(?:responsible for|duties (?:include|included)|tasked with|in charge of|worked on|"
    r"helped (?:to|with|out)|assisted (?:with|in)|involved in|participated in|exposure to|"
    r"familiar with|various|etc|and so on|a number of|hard[ -]?working|team player)\b",
    re.I,
)
_PLACEHOLDER = re.compile(r"\[[^\]]*\]")
# Numbers that are part of a name or a date say nothing about a result.
_NAMED_NUMBER = re.compile(
    r"\b(?:windows|microsoft|office|level|year|key stage|iso|grade|version|server|python|band|"
    r"phase|stage|sage|dynamics|html|tier|class|room|page|java|jdk|angular|react|boot|"
    r"oracle|php|node|ubuntu|junit|es)\s+\d[\d.]*|\b(?:19|20)\d\d\b|\b24/7\b",
    re.I,
)
NUMBER = re.compile(
    r"(?<![\w.])[£$€]?\d[\d,.]*(?:%|\+|k|m|bn|x)?(?!\w)|\b(?:two|three|four|five|six|seven|eight|"
    r"nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|"
    r"thirty|forty|fifty|sixty|seventy|eighty|ninety|hundreds?|thousands?|millions?|dozens?)\b",
    re.I,
)
_SMALL_WORDS = set(
    """
    a an and as at be been by for from i in into is it its my of on or our that the their them this
    to was we were which while with work worked working task tasks thing things stuff duty duties
    responsible various etc job made making did doing do
    """.split()
)


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_][\w'’&/+#.-]*", _PLACEHOLDER.sub(" x ", text))


def count_words(text: str) -> int:
    return len(_words(text))


def first_word(text: str) -> str:
    return next(iter(_words(text)), "")


def weak_phrases(text: str) -> list[str]:
    return [match[0].lower() for match in _WEAK.finditer(text)]


def score_bullet(text: str) -> Bullet:
    text = _BULLET.sub("", text.strip())
    words = _words(text)
    verb = _first_verb(words)
    meaningful = {word.lower().strip(".") for word in words[1:]} - _SMALL_WORDS - {"x"}
    numbers = _NAMED_NUMBER.sub(" ", _PLACEHOLDER.sub(" ", text))

    checks = [
        Check("Starts with a strong action verb", 2 if verb else 0, 2),
        Check(
            "Says clearly what was done",
            2 if len(meaningful) >= 4 else 1 if len(meaningful) >= 2 else 0,
            2,
        ),
        Check(
            "Shows a result or purpose",
            2 if verb in RESULT_VERBS or _RESULT.search(text) else 0,
            2,
        ),
        Check("Contains a real number", 2 if NUMBER.search(numbers) else 0, 2),
        Check("Is 10 to 28 words long", 1 if 10 <= len(words) <= 28 else 0, 1),
        Check("Avoids weak phrases", 0 if _WEAK.search(text) else 1, 1),
    ]
    return Bullet(text=text, score=sum(check.points for check in checks), checks=checks)


def _first_verb(words: list[str]) -> str | None:
    """Return the plain form of the first word if it is a strong verb."""
    position = 0
    if len(words) > 1 and words[0].lower().endswith("ly"):
        position = 1  # "Successfully managed"
    elif len(words) > 1 and words[0].lower() == "i":
        position = 1
    if position >= len(words):
        return None
    return strong_verb(words[position])


def strong_verb(word: str) -> str | None:
    """Return the plain form of a word if it is a strong verb, in any form."""
    word = word.lower().strip(".,")
    word = _IRREGULAR.get(word, word)
    forms = [word]
    if word.endswith("s"):
        forms += [word[:-1], word[:-2]]
    if word.endswith("ied") or word.endswith("ies"):
        forms.append(f"{word[:-3]}y")
    for ending in ("ed", "ing"):
        if word.endswith(ending):
            stem = word[: -len(ending)]
            forms += [stem, f"{stem}e"]
            if len(stem) > 2 and stem[-1] == stem[-2]:
                forms.append(stem[:-1])  # planned, plan
    return next((form for form in forms if form in _STRONG_VERBS), None)
