"""Check spelling and grammar with LanguageTool, running on this computer.

LanguageTool is a separate Java program. Everything else still works if it is
not installed.
"""

import logging
import re
import urllib.parse
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache

from server import config, processes
from server.bullets import join_lines
from server.keywords import skill_words

logger = logging.getLogger(__name__)

START_SECONDS = 90
CHECK_SECONDS = 60
MAX_SUGGESTIONS = 3

# Matters of taste, or normal in a CV.
_SKIP_CATEGORIES = (
    "TYPOGRAPHY,STYLE,REDUNDANCY,COLLOQUIALISMS,CREATIVE_WRITING,PLAIN_ENGLISH,WIKIPEDIA,"
    "BRE_STYLE_OXFORD_SPELLING"
)
_SKIP_RULES = (
    "DASH_RULE,BACHELOR_ABBR,MASTER_ABBR,EN_COMPOUNDS_A_LEVELS,UPPERCASE_SENTENCE_START,"
    "OXFORD_SPELLING_Z_NOT_S"
)

# Each error in 100 words costs this many points out of 100. Shorter texts are
# treated as if they had 200 words, so that one slip does not ruin the score.
ERROR_COST = 20
FEWEST_WORDS = 200


@dataclass
class Issue:
    text: str
    message: str
    suggestions: list[str]
    line: str


def score(cv_text: str, issues: list[Issue]) -> float:
    words = max(FEWEST_WORDS, len(cv_text.split()))
    return max(0.0, 100 - ERROR_COST * len(issues) * 100 / words)


def check(cv_text: str, language: str = "en-GB") -> list[Issue] | None:
    """List the mistakes in a CV, or return None if LanguageTool is unavailable."""
    port = languagetool.start()
    if port is None:
        return None
    lines = join_lines(cv_text)
    # The empty lines keep one bullet from being read as part of the next.
    text = "\n\n".join(lines)
    try:
        matches = _matches(port, text, language)
    except (OSError, ValueError) as error:
        logger.warning("The grammar check failed: %s", type(error).__name__)
        return None
    return _real_mistakes(lines, text, matches)


# --- Leaving out false alarms ----------------------------------------------


def _real_mistakes(lines: list[str], text: str, matches: list[dict]) -> list[Issue]:
    """Drop anything that looks like a name, a company or a technical term."""
    places = []  # where each line starts
    position = 0
    for line in lines:
        places.append((position, line))
        position += len(line) + 2

    # LanguageTool counts some symbols, such as emoji, as two characters.
    encoded = text.encode("utf-16-le")
    issues = []
    for match in matches:
        start = len(encoded[: 2 * match["offset"]].decode("utf-16-le", "ignore"))
        end = len(encoded[: 2 * (match["offset"] + match["length"])].decode("utf-16-le", "ignore"))
        line_start, line = next(p for p in reversed(places) if p[0] <= start)
        word = text[start:end]
        suggestions = [item["value"] for item in match["replacements"][:MAX_SUGGESTIONS]]
        if match["rule"]["category"]["id"] == "TYPOS" and not _is_misspelt(
            word, suggestions, line, start - line_start
        ):
            continue
        issues.append(Issue(word, match["message"], suggestions, line))
    return issues


def _is_misspelt(
    word: str, suggestions: list[str], line: str, position: int
) -> bool:
    before = line[:position].split(" ")[-1]
    after = line[position + len(word) :]
    token = before + word + after.split(" ")[0]
    if re.search(r"@|/|\w\.\w", token):
        return False  # an email address or a web link
    if word.lower() in skill_words():
        return False
    if re.search(r"\d|\w[A-Z]", word):
        return False  # CCNA, CompTIA, B2B
    if word[0].isupper():
        # Probably a name, unless it starts a sentence or belongs to a heading.
        starts_sentence = not line[:position].strip("•-*– ") and re.match(r"\s+[a-z]", after)
        return bool(starts_sentence) or _is_misspelt_heading(line)
    if len(word) > 4:
        # An unknown word is often a tool, such as kubectl, unless it is very
        # close to an ordinary word.
        return bool(suggestions) and SequenceMatcher(None, word, suggestions[0]).ratio() > 0.8
    return True


_COMMON_HEADINGS = (
    "experience work experience professional experience employment history education "
    "qualifications skills key skills technical skills summary professional summary profile "
    "projects certifications references interests languages achievements"
).split()


def _is_misspelt_heading(line: str) -> bool:
    """True for a line such as "Proffesional Experiance"."""
    words = re.findall(r"[^\W\d_]+", line.lower())
    return 0 < len(words) <= 3 and all(
        max(SequenceMatcher(None, word, known).ratio() for known in _COMMON_HEADINGS) >= 0.8
        for word in words
    )


# --- Running LanguageTool --------------------------------------------------


def _jar():
    return config.LANGUAGETOOL_PATH / "languagetool-server.jar"


def _command(port: int) -> processes.Command:
    return processes.Command(
        [
            str(config.JAVA_PATH),
            "-Xmx1g",
            "-cp",
            _jar().name,
            "org.languagetool.server.HTTPServer",
            "--port",
            str(port),
            "--notLogIP",
        ],
        config.LANGUAGETOOL_PATH,
    )


@lru_cache(maxsize=4)
def _matches(port: int, text: str, language: str) -> list[dict]:
    """Check a text once, although the panel scores it for a role and for a job."""
    return _ask(port, text, CHECK_SECONDS, language)


def _ask(port: int, text: str, seconds: float, language: str = "en-GB") -> list[dict]:
    data = urllib.parse.urlencode(
        {
            "language": language,
            "text": text,
            "disabledCategories": _SKIP_CATEGORIES,
            "disabledRules": _SKIP_RULES,
        }
    ).encode()
    return processes.ask(port, "/v2/check", data, seconds)["matches"]


languagetool = processes.Program(
    name="LanguageTool",
    is_installed=lambda: config.JAVA_PATH.exists() and _jar().exists(),
    command=_command,
    # The first check is slow, so it is done here with a dummy text.
    is_ready=lambda port, seconds: _ask(port, "This is a test.", seconds),
    start_seconds=START_SECONDS,
)
