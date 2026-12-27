"""Find skills in a CV and a job description.

The skills come from the JSON files in the profiles folder. To support a new
field of work, add a file there. No code needs to change.
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PROFILE_FOLDER = Path(__file__).parent / "profiles"

REQUIRED_WEIGHT = 2
PREFERRED_WEIGHT = 1

# A CV that scores below this for every profile is probably about another field.
CLOSE_ENOUGH = 0.2


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    titles: tuple[str, ...]
    typical_work: tuple[str, ...]
    skills: dict[str, bool]  # each skill, and whether it is a core one


@dataclass(frozen=True)
class JobSkills:
    required: tuple[str, ...]
    preferred: tuple[str, ...]
    text: str  # the job description without sections such as benefits


@lru_cache
def _load() -> tuple[dict[str, Profile], dict[str, re.Pattern], dict[str, re.Pattern]]:
    """Read the profiles, and prepare one search pattern for each skill."""
    profiles = {}
    plain: dict[str, set[str]] = {}
    exact: dict[str, set[str]] = {}
    for path in sorted(PROFILE_FOLDER.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for skill in data["skills"]:
            names = [skill["name"], *skill.get("also", [])]
            if skill.get("match_case"):
                # A short name that is also an ordinary word, such as Excel.
                exact.setdefault(skill["name"], set()).update(
                    {re.escape(skill["name"]), re.escape(skill["name"].upper())}
                )
                names = names[1:]
            for name in names:
                words = _simplify(name).split()
                plain.setdefault(skill["name"], set()).update({" ".join(words), "".join(words)})
        if not data.get("shared"):
            profiles[path.stem] = Profile(
                id=path.stem,
                name=data["name"],
                titles=tuple(data["titles"]),
                typical_work=tuple(data["typical_work"]),
                skills={skill["name"]: skill.get("core", False) for skill in data["skills"]},
            )
    return (
        profiles,
        {name: re.compile(rf"(?<!\S)(?:{_either(words)})(?!\S)") for name, words in plain.items()},
        {name: re.compile(rf"(?<![\w&])(?:{'|'.join(sorted(words))})(?![\w&])") for name, words in exact.items()},
    )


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
            for name in [skill["name"], *skill.get("also", [])]:
                if name.islower() and " " in name:
                    continue  # ordinary words, such as "analyzing data"
                words.update(re.findall(r"[^\W_]+", name.lower()))
    return frozenset(words)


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


def closest_profile(cv_text: str, found: set[str]) -> tuple[Profile, bool]:
    """Pick the profile with the best share of skills and job titles in the CV.

    Also says whether the match is close enough to mean much.
    """
    simple = f" {_simplify(cv_text)} "

    def closeness(profile: Profile) -> float:
        has_title = any(f" {_simplify(title)} " in simple for title in profile.titles)
        return share_found(profile.skills, found) + 0.25 * has_title

    # Sorted by name first, so that a tie always gives the same answer.
    best = max(sorted(profiles().values(), key=lambda profile: profile.id), key=closeness)
    return best, closeness(best) >= CLOSE_ENOUGH
