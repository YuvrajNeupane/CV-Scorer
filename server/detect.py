"""Decide whether some text is a CV, by adding up points for typical signals.

Only English CVs are recognised.

To check a file:
    python -m server.detect private/my-cv.pdf
"""

import re
import sys
from dataclasses import dataclass
from pathlib import Path

from server import config

MAX_HEADINGS = 4
MAX_POINTS = 10
TOP_LINES = 15
LONGEST_HEADING = 6  # words


@dataclass
class Signal:
    name: str
    points: int
    found: list[str]


@dataclass
class Detection:
    is_cv: bool
    confidence: float
    points: int
    signals: list[Signal]


def detect(text: str) -> Detection:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    top = "\n".join(lines[:TOP_LINES])
    signals = []

    found = headings(lines)
    if found:
        signals.append(Signal("headings", min(len(found), MAX_HEADINGS), found))

    contact = [
        name for name, pattern in (("email", _EMAIL), ("phone", _PHONE)) if pattern.search(top)
    ]
    if contact:
        signals.append(Signal("contact details near the top", 2, contact))

    profiles = [
        name
        for name, link, word in _PROFILE_LINKS
        # The word alone near the top is usually a link with a hidden address.
        if link.search(text) or word.search(top)
    ]
    if profiles:
        signals.append(Signal("profile link", 1, profiles))

    # Joined with line breaks, because a range can be split over two lines.
    joined = "\n".join(lines)
    ranges = list(DATE_RANGE.finditer(joined))
    if len(ranges) >= 2:
        signals.append(Signal("date ranges", 2, [f"{len(ranges)} date ranges"]))

    titles = _job_titles_near(lines, joined, ranges)
    if titles:
        signals.append(Signal("job titles near dates", 1, titles))

    points = sum(signal.points for signal in signals)
    return Detection(
        is_cv=points >= config.CV_MIN_POINTS and len(found) >= config.CV_MIN_HEADINGS,
        confidence=points / MAX_POINTS,
        points=points,
        signals=signals,
    )


# --- Headings --------------------------------------------------------------

_HEADINGS = {
    "Experience": r"(?:(?:work|working|professional|relevant|career|teaching|employment|industry|"
    r"volunteer|other|previous|key|selected) )*(?:experience|history)"
    r"|employment|academic appointments|positions held",
    "Education": r"(?:academic |formal )?(?:education|qualifications)|academic background"
    r"|education(?:al)? (?:history|background|qualifications)",
    "Skills": r"(?:(?:key|core|technical|professional|relevant|transferable|personal|it|digital|"
    r"computer|soft|hard|main) )*(?:skills|competencies|strengths)"
    r"|skills summary|areas of expertise|technologies",
    "Summary": r"(?:(?:professional|personal|career|executive) )?"
    r"(?:summary|profile|statement|objective)|about me",
    "Projects": r"(?:(?:personal|key|selected|academic|university|recent) )*projects",
    "Certifications": r"(?:professional )?(?:certifications?|certificates|accreditations)"
    r"|licen[cs]es",
}
_HEADING_PATTERNS = {name: re.compile(pattern) for name, pattern in _HEADINGS.items()}
_SPACED_LETTERS = re.compile(r"(?:\w ){3,}\w")


def heading_name(line: str) -> str | None:
    """Return the standard name of a heading, or None if the line is not one."""
    line = line.strip()
    if _SPACED_LETTERS.fullmatch(line):
        line = line.replace(" ", "")  # E X P E R I E N C E
    words = re.sub(r"[^a-z&/ ]", " ", line.lower()).split()
    if not 1 <= len(words) <= LONGEST_HEADING:
        return None
    # A shared heading, such as "Education and Training", counts once.
    for part in re.split(r" (?:and|&|/) |/", " ".join(words)):
        for name, pattern in _HEADING_PATTERNS.items():
            if pattern.fullmatch(part):
                return name
    return None


def headings(lines: list[str]) -> list[str]:
    """List the standard headings that appear on a short line of their own."""
    return list(dict.fromkeys(name for line in lines if (name := heading_name(line))))


# --- Contact details and links ---------------------------------------------

_EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]+\.[\w.-]+")
# Ten or more digits starting with +, 0 or a bracketed area code.
_PHONE = re.compile(r"(?<![\w/])(?:\+\d|0\d|\(\d{2,5}\))(?:[ ().-]{0,2}\d){7,13}(?![\w/])")
_PROFILE_LINKS = [
    ("LinkedIn", re.compile(r"linkedin\.com/(?:in|pub)/", re.I), re.compile(r"\blinkedin\b(?!\.com)", re.I)),
    ("GitHub", re.compile(r"github\.com/\w|\w\.github\.io", re.I), re.compile(r"\bgithub\b(?!\.com)", re.I)),
]

# --- Dates and job titles --------------------------------------------------

_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
_YEAR = r"(?:19|20)\d\d"
_DAY = r"(?:\d{1,2}(?:st|nd|rd|th)?\s)?"
_DATE = rf"(?:{_DAY}{_MONTH},?\s{_YEAR}|(?:\d\d?/)?\d\d?/{_YEAR}|{_YEAR})"
DATE_RANGE = re.compile(
    rf"\b(?:{_DATE}|{_MONTH})\s?(?:[-–—]|to|until|till)\s?"
    rf"(?:{_DATE}|present|current|now|ongoing|today|date)\b(?![-/]\d)",
    re.I,
)
_JOB_TITLE = re.compile(
    r"\b(?:accountant|administrator|advis[eo]r|agent|analyst|apprentice|architect|assistant|"
    r"associate|barista|bartender|carer|cashier|chef|clerk|cleaner|consultant|coordinator|"
    r"designer|developer|director|driver|editor|engineer|executive|fellow|head of|housekeeper|"
    r"intern|lead|lecturer|manager|nurse|officer|operative|operator|owner|porter|president|"
    r"programmer|receptionist|representative|researcher|scientist|secretary|specialist|"
    r"supervisor|teacher|technician|tester|trainee|trainer|tutor|volunteer|waiter|waitress|"
    r"warden|worker|writer)\b",
    re.I,
)
LONGEST_TITLE_LINE = 15  # words


def _job_titles_near(lines: list[str], joined: str, ranges: list[re.Match]) -> list[str]:
    """List job titles on the same line as a date range, or up to two lines above.

    Long lines are sentences, not job titles.
    """
    # Each line is looked at once, however many dates it has.
    nearby = set()
    row = position = 0
    for match in ranges:
        row += joined.count("\n", position, match.start())
        position = match.start()
        nearby.update(range(max(0, row - 2), row + 1))

    titles = set()
    for line in (lines[row] for row in nearby):
        if line.startswith("•") or len(line.split()) > LONGEST_TITLE_LINE:
            continue
        if title := _JOB_TITLE.search(line):
            titles.add(title[0].lower())
    return sorted(titles)


# --- Checking a file by hand -----------------------------------------------


def _main() -> int:
    # Only this part reads files, and extract.py needs this module.
    from server.extract import ExtractError, extract

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) != 2:
        print("Usage: python -m server.detect <a PDF, DOCX or TXT file>")
        return 2
    path = Path(sys.argv[1])
    try:
        data = path.read_bytes()
        is_text = path.suffix.lower() == ".txt"
        result = detect(data.decode("utf-8-sig", "replace") if is_text else extract(data).text)
    except OSError as error:
        print(f"Could not open the file: {error.strerror}")
        return 1
    except ExtractError as error:
        print(error.message)
        return 1

    print("This looks like a CV." if result.is_cv else "This does not look like a CV.")
    print(f"Points: {result.points} out of {MAX_POINTS}")
    for signal in result.signals:
        print(f"  +{signal.points} {signal.name}: {', '.join(signal.found)}")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
