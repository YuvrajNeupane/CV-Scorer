"""Find skills in a CV and a job description.

The skills come from the JSON files in the profiles folder. To support a new
field of work, add a file there. No code needs to change.

Most skills have the name that ESCO, the European list of skills, gives them.
A skill that several roles share is described once, in general.json, and the
other files only name it.

Each skill can have two lists of other names. Both count towards the score:
    also     other names for exactly the same thing, such as "PowerBI"
    related  things that show the skill but are not equal to it, such as
             "Zendesk" for ticketing systems. Names that are equal to each
             other go in a list of their own.
Only equal names are ever suggested as a different wording, because swapping
"Zendesk" for "ServiceNow" would invent a skill.
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from server.bullets import strong_verb
from server.detect import _JOB_TITLE

PROFILE_FOLDER = Path(__file__).parent / "profiles"

REQUIRED_WEIGHT = 2
PREFERRED_WEIGHT = 1


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    field: str  # such as "Hospitality"
    titles: tuple[str, ...]  # other job titles that count as this role
    typical_work: tuple[str, ...]
    skills: dict[str, bool]  # each skill, and whether it is a core one


@dataclass(frozen=True)
class JobSkills:
    required: tuple[str, ...]
    preferred: tuple[str, ...]
    text: str  # the job description without sections such as benefits


@dataclass(frozen=True)
class Keyword:
    use: str  # the words in the job description
    now: str  # the words in the CV, which mean the same


@lru_cache
def _load() -> tuple[dict[str, Profile], dict[str, re.Pattern], dict[str, re.Pattern]]:
    """Read the profiles, and prepare one search pattern for each skill."""
    profiles = {}
    plain: dict[str, set[str]] = {}
    exact: dict[str, set[str]] = {}
    files = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted(PROFILE_FOLDER.glob("*.json"))}
    match_case = {skill["name"] for data in files.values() for skill in data["skills"] if skill.get("match_case")}
    for role, data in files.items():
        for skill in data["skills"]:
            names = [name for group in _groups(skill) for name in group]
            if skill["name"] in match_case:
                # A short name that is also an ordinary word, such as Excel.
                exact.setdefault(skill["name"], set()).update(
                    {re.escape(skill["name"]), re.escape(skill["name"].upper())}
                )
                names = names[1:]
            for name in names:
                words = _simplify(name).split()
                plain.setdefault(skill["name"], set()).update({" ".join(words), "".join(words)})
        if not data.get("shared"):
            profiles[role] = Profile(
                id=role,
                name=data["name"],
                field=data.get("field", "Other"),
                titles=tuple(data["titles"]),
                typical_work=tuple(data["typical_work"]),
                skills={skill["name"]: skill.get("core", False) for skill in data["skills"]},
            )
    return (
        profiles,
        {name: re.compile(rf"(?<!\S)(?:{_either(words)})(?!\S)") for name, words in plain.items()},
        {name: re.compile(rf"(?<![\w&])(?:{'|'.join(sorted(words))})(?![\w&])") for name, words in exact.items()},
    )


def _groups(skill: dict) -> list[list[str]]:
    """Return the names of a skill, with those that are equal in one list."""
    related = [names if isinstance(names, list) else [names] for names in skill.get("related", [])]
    # ESCO writes "manage budgets" and "Java (computer programming)". Only the first is a wording.
    official = skill.get("esco", "")
    wording = [official] if " " in official and "(" not in official else []
    return [list(dict.fromkeys([skill["name"], *skill.get("also", []), *wording])), *related]


def _either(words: set[str]) -> str:
    return "|".join(sorted(map(re.escape, words), key=lambda word: (-len(word), word)))


def _simplify(text: str) -> str:
    """Reduce text to plain words, so that "Power-BI" and "power bi" are equal."""
    text = unicodedata.normalize("NFKC", text).lower().replace("&", " and ")
    text = re.sub(r"(?<!\w)\.net\b", "dotnet", text)
    words = re.findall(r"[^\W_]+[+#]*", text)
    # Dropping a final "s" makes "report" and "reports" equal.
    return " ".join(
        word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word
        for word in words
    )


def profiles() -> dict[str, Profile]:
    return _load()[0]


# Text that looks like a skill but is not: "this role reports to the manager",
# web and email addresses, and letters from headings such as "S K I L L S".
_NOT_A_SKILL = re.compile(
    r"\breport(?:s|ing)?\s+(?:directly\s+)?(?:in)?to\b|\S+@\S+|\bhttps?://\S+|\b[\w.-]+\.com/\S*"
    r"|(?<!\S)(?:\w ){3,}\w(?!\S)",
    re.I,
)


def find_skills(text: str) -> set[str]:
    """Return each known skill in the text once, however often it is repeated."""
    _, plain, exact = _load()
    text = _NOT_A_SKILL.sub(" ", text)
    simple = _simplify(text)
    places = [
        (match.start(), match.end(), name)
        for name, pattern in plain.items()
        for match in pattern.finditer(simple)
    ]
    # Sorted so that a longer name comes before any shorter one inside it. The
    # longer one wins: "Azure AD" is Active Directory, and not Azure as well.
    found = set()
    furthest, longest = 0, (0, 0)
    for start, end, name in sorted(places, key=lambda place: (place[0], -place[1])):
        if end > furthest or (start, end) == longest:
            found.add(name)
            furthest, longest = end, (start, end)
    return found | {name for name, pattern in exact.items() if pattern.search(text)}


@lru_cache
def skill_words() -> frozenset[str]:
    """Return every word used in a skill, which a spelling check should accept."""
    words = set()
    for path in PROFILE_FOLDER.glob("*.json"):
        for skill in json.loads(path.read_text(encoding="utf-8"))["skills"]:
            for name in (name for group in _groups(skill) for name in group):
                if name.islower() and " " in name:
                    continue  # ordinary words, such as "analyzing data"
                words.update(re.findall(r"[^\W_]+", name.lower()))
    return frozenset(words)


# --- The same thing in other words -----------------------------------------


@lru_cache
def _equal_names() -> dict[str, list[list[str]]]:
    """Return the names of each skill in all profiles, grouped by meaning."""
    equal: dict[str, list[list[str]]] = {}
    for path in sorted(PROFILE_FOLDER.glob("*.json")):
        for skill in json.loads(path.read_text(encoding="utf-8"))["skills"]:
            first, *related = _groups(skill)
            groups = equal.setdefault(skill["name"], [[]])
            groups[0] = list(dict.fromkeys([*groups[0], *first]))
            groups += [group for group in related if group not in groups]
    return equal


def other_words(cv_text: str, job_text: str) -> list[Keyword]:
    """List what the CV and the job both mention, but in different words."""
    keywords = {}  # by the job's words, because two skills can share a name
    for skill in sorted(find_skills(cv_text) & find_skills(job_text)):
        for group in _equal_names()[skill]:
            cv_names = _names_used(skill, group, cv_text)
            job_names = _names_used(skill, group, job_text)
            if cv_names and job_names and not cv_names.keys() & job_names.keys():
                # The longest is the fullest, such as "Microsoft Azure".
                use, now = (max(names.values(), key=len) for names in (job_names, cv_names))
                keywords.setdefault(use.lower(), Keyword(use=use, now=now))
                break
    return list(keywords.values())


def _names_used(skill: str, names: list[str], text: str) -> dict[str, str]:
    """Return which of the names are in the text, as they are written there.

    The keys are equal for names that differ only in spaces, hyphens, capital
    letters or a final "s", because those are not different words.
    """
    exact = _load()[2].get(skill)
    text = _NOT_A_SKILL.sub(" ", text)
    simple = f" {_simplify(text)} "
    used = {}
    for name in names:
        words = _simplify(name).split()
        if exact and name == skill:
            is_used = exact.search(text)
        else:
            is_used = f" {' '.join(words)} " in simple or f" {''.join(words)} " in simple
        if is_used:
            letters = [r"(?:and|&)" if word == "and" else f"{re.escape(word)}s?" for word in words]
            written = re.search(rf"(?<!\w){r'[\W_]*'.join(letters)}(?!\w)", text, re.I)
            used["".join(words)] = " ".join(written[0].split()) if written else name
    return used


def written_as(skill: str, text: str) -> list[str]:
    """Return the words in the text that show this skill, as they are written there."""
    return [words for group in _equal_names()[skill] for words in _names_used(skill, group, text).values()]


# --- Job descriptions ------------------------------------------------------

_PREFERRED = re.compile(
    r"\b(?:desirable|desired|preferred|preferably|nice[ -]to[ -]haves?|ideally|advantage(?:ous)?|"
    r"a plus|a bonus|bonus points|beneficial|would be (?:useful|helpful|great|good)|"
    r"(?:is|are) (?:useful|helpful)|not (?:essential|required|necessary)|optional)\b",
    re.I,
)
_NOT_SKILLS = re.compile(
    r"\b(?:benefits|perks|what we offer|we offer|about us|who we are|about the company|"
    r"how to apply|salary|hours|closing date|equal opportunit\w+|our values)\b",
    re.I,
)
_REQUIRED = re.compile(
    r"\b(?:essential|required|requirements?|must[ -]haves?|responsibilit\w+|duties|the role|"
    r"about you|you will|who you are|skills|experience|qualifications|person specification|"
    r"what you|looking for)\b",
    re.I,
)
_LONGEST_HEADING = 7  # words


def read_job(description: str) -> JobSkills:
    """Sort the skills in a job description into required and preferred."""
    required: set[str] = set()
    preferred: set[str] = set()
    kept = []
    section = "required"
    for line in filter(None, map(str.strip, description.splitlines())):
        heading = _section(line, section)
        if heading:
            section = heading
        if section == "ignore":
            continue
        kept.append(line)
        for sentence in re.split(r"(?<=[.;!?])\s+", line):
            is_preferred = section == "preferred" or _PREFERRED.search(sentence)
            (preferred if is_preferred else required).update(find_skills(sentence))
    return JobSkills(
        required=tuple(sorted(required)),
        preferred=tuple(sorted(preferred - required)),
        text="\n".join(kept),
    )


def _section(line: str, current: str) -> str | None:
    """If the line is a heading, say what kind of section it starts."""
    if (
        len(line.split()) > _LONGEST_HEADING
        or line.startswith(("•", "-", "*"))
        or line.endswith((".", ",", ";"))
    ):
        return None
    if _PREFERRED.search(line):
        # "Tableau (desirable)" is about one skill, and does not start a section.
        return None if find_skills(line) else "preferred"
    if _NOT_SKILLS.search(line):
        return "ignore"
    if _REQUIRED.search(line) or line.endswith(":"):
        return "required"
    # Any other short line ends a section about benefits, to avoid missing skills.
    return "required" if current == "ignore" and line.istitle() else None


# How a line about the work or the person starts, besides with a verb.
_ASKS = re.compile(
    r"(?:you(?:['’]ll| will| must| should| have| are)|ability|able|at least|confident|excellent|experience|"
    r"experienced|familiar|familiarity|good|knowledge|must|previous|proven|strong|understanding|"
    r"assist|deal|handle|help|liaise|respond|support|take|undertake|work)\b",
    re.I,
)


def job_asks(job_text: str) -> list[str]:
    """Return the lines about what the person will do or must have.

    This leaves out headings, the job title, and what the employer says about itself.
    """
    lines = list(filter(None, map(str.strip, job_text.splitlines())))
    asks = []
    for number, line in enumerate(lines):
        if line.startswith(("•", "-", "–", "*")):
            asks.append(line)
        elif not (number == 0 and job_title(line) == line) and not line.endswith(":"):
            for sentence in re.split(r"(?<=[.;!?])\s+", line):
                if len(sentence.split()) > 2 and (_ASKS.match(sentence) or strong_verb(sentence.split()[0])):
                    asks.append(sentence)
    return asks


# --- Comparing -------------------------------------------------------------


def share_found(wanted: dict[str, bool], found: set[str]) -> float:
    """Return how much of the wanted list was found, from 0 to 1.

    The list says for each skill whether it is required, which counts double.
    """
    weights = {
        name: REQUIRED_WEIGHT if required else PREFERRED_WEIGHT
        for name, required in wanted.items()
    }
    total = sum(weights.values())
    return sum(weight for name, weight in weights.items() if name in found) / total if total else 0


_LONGEST_TITLE_LINE = 14  # words, such as a title with an employer and dates


def title_in(profile: Profile, cv_text: str) -> str:
    """Return the job title in the CV that counts as this role, or nothing.

    Bullets are left out, because they also name other people's jobs.
    """
    lines = [line for line in cv_text.splitlines() if len(line.split()) <= _LONGEST_TITLE_LINE]
    lines = [f" {_simplify(line)} " for line in lines if not line.lstrip().startswith(("•", "-", "*"))]
    for title in (profile.name, *profile.titles):
        if any(f" {_simplify(title)} " in line for line in lines):
            return title
    return ""


_LONGEST_TITLE = 8  # words


def job_title(description: str) -> str:
    """Return the first line of a job description if it looks like a title."""
    line = next(filter(None, map(str.strip, description.splitlines())), "")
    line = re.sub(r"^(?:job title|title|position|role|vacancy)\s*[:–-]\s*", "", line, flags=re.I)
    is_title = 0 < len(line.split()) <= _LONGEST_TITLE and not line.endswith((".", ":", ",", ";"))
    is_heading = _section(line, "required") and not _JOB_TITLE.search(line)
    if not is_title or line.startswith(("•", "-", "*")) or is_heading:
        return "this job"
    return line
