"""What employers in a country expect of a CV, and how well a CV follows it.

ATS software is much the same everywhere. What differs is custom: the length, a
photo, and personal details. The rules are in countries.json, each with the page
that it comes from. Where that page says nothing about something, the rule is
null, the panel says so, and no points are lost.
"""

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from server.details import Reasons

GOOD, IMPROVE, INFO = "good", "improve", "info"

LEAVE_OUT, OPTIONAL, USUAL = "leave_out", "optional", "usual"

_FILE = Path(__file__).with_name("countries.json")
_EURES = "https://eures.europa.eu/living-and-working/living-and-working-conditions/living-and-working-conditions-{}_en"

# One page of a CV holds about this many words. Word does not tell an add-in how
# many pages there are.
WORDS_PER_PAGE = 500
FEWEST_WORDS = 150
# Used where the source gives no number of pages.
USUAL_PAGES = 2

# Points out of 100, before those that do not apply are left out.
LENGTH_POINTS = 40
DETAIL_POINTS = 40
EACH_DETAIL = 20
PHOTO_POINTS = 20
CONSENT_POINTS = 20


@dataclass(frozen=True)
class Country:
    id: str  # the ISO code
    name: str
    also: tuple[str, ...]  # other names that people type
    pages: int | None
    photo: str | None
    details: dict[str, str | None]  # the rule for each personal detail
    source: str
    url: str
    places: tuple[str, ...]  # to recognise where a job is
    english: str = "en-GB"  # for the spelling check
    official: bool = True
    consent: bool = False
    language: str = ""
    references: str = ""
    notes: tuple[str, ...] = ()


@dataclass
class Rule:
    """One line of advice for a country."""

    name: str
    text: str
    status: str
    items: list[str] = field(default_factory=list)  # what to take out


@dataclass
class Advice:
    id: str
    name: str
    rules: list[Rule]
    source: str
    url: str
    official: bool


@dataclass
class JobCountry:
    """Where a job seems to be, and the words that say so."""

    id: str
    name: str
    found: list[str]


@lru_cache(maxsize=1)
def countries() -> dict[str, Country]:
    found = {}
    for item in json.loads(_FILE.read_text(encoding="utf-8"))["countries"]:
        source = item["source"]
        name, url = source if isinstance(source, list) else (
            "EURES, the EU's job service",
            _EURES.format(source),
        )
        found[item["id"]] = Country(
            id=item["id"],
            name=item["name"],
            also=tuple(item["also"]),
            pages=item["pages"],
            photo=item["photo"],
            details={key: item.get(key) for key in _DETAILS},
            source=name,
            url=url,
            places=tuple(item["places"]),
            english=item.get("english", "en-GB"),
            official=item.get("official", True),
            consent=item.get("consent", False),
            language=item.get("language", ""),
            references=item.get("references", ""),
            notes=tuple(item.get("notes", ())),
        )
    return dict(sorted(found.items(), key=lambda pair: pair[1].name))


def in_sentence(country: Country) -> str:
    """Return the name as it is used after "for" or "in"."""
    return f"the {country.name}" if country.id in ("GB", "US", "NL") else country.name


# --- Personal details ------------------------------------------------------

# What each rule in countries.json is about, and how a CV shows it. A pattern must
# match from the start of a line or a part of it, so that "Gender pay gap report"
# is not taken for a personal detail.
_DETAILS = {
    "birth": {
        "date of birth": r"(?:date of birth|birth ?date|d\.?o\.?b\.?)\b|born\b.*\d",
        "age": r"age\s*[:–-]\s*\d|aged? \d\d\b",
    },
    "marital": {
        "marital status": r"(?:marital|civil) status|(?:married|single|divorced|widowed)$",
    },
    "nationality": {"nationality": r"(?:nationality|citizenship)\s*[:–-]|nationality \w+$"},
    "gender": {"gender": r"(?:gender|sex)\s*[:–-]|(?:male|female)$"},
    "family": {"father's or mother's name": r"(?:father|mother|husband|spouse)(?:['’]?s)? name"},
}
# Nowhere needed on a CV, and useful to a thief.
_ALWAYS_LEAVE_OUT = {
    "religion": r"religion\s*[:–-]",
    "passport number": r"passport (?:no|number)",
    "national ID number": r"(?:aadhaa?r|pan (?:no|number|card)|national insurance|ni (?:no|number)|"
    r"social security (?:no|number)|ssn|pps ?n?(?:o|umber)?|bsn|national id)\b(?!.*\b(?:system|policy|claims)\b)",
}
_BETWEEN_DETAILS = re.compile(r"\s*[|;•·,]\s*|\t")


def _shown(lines: list[str], patterns: dict[str, str]) -> list[str]:
    """List the details that a CV gives."""
    pieces = [piece for line in lines for piece in _BETWEEN_DETAILS.split(line.strip()) if piece]
    return [
        name
        for name, pattern in patterns.items()
        if any(re.match(pattern, piece, re.I) for piece in pieces)
    ]


_CONSENT = re.compile(
    r"GDPR|RODO|2016/679|196/2003|18/2018|dati personali|danych osobowych|osobných údajov|"
    r"(?:consent|agree|authori[sz]e)\b.{0,80}\bpersonal data|personal data.{0,80}\bconsent",
    re.I | re.S,
)


# --- Judging a CV ----------------------------------------------------------


def judge(country: Country, cv_text: str, has_picture: bool | None) -> tuple[Reasons, float, Advice]:
    """Say what follows a country's custom and what does not, with a value out of 100.

    has_picture is None if that is unknown, because only text was given.
    """
    reasons = Reasons()
    lines = cv_text.splitlines()
    rules = [
        _length(country, cv_text, reasons),
        _photo(country, has_picture, reasons),
        *_personal_details(country, lines, reasons),
        _language(country),
    ]
    if country.consent:
        rules.append(_consent(country, cv_text, reasons))
    if country.references:
        rules.append(Rule("References", country.references, INFO))
    rules += [Rule("Good to know", note, INFO) for note in country.notes]

    earned, lost = (sum(share for share, _ in items) for items in (reasons.earned, reasons.lost))
    advice = Advice(country.id, country.name, rules, country.source, country.url, country.official)
    return reasons, 100 * earned / (earned + lost), advice


def _length(country: Country, cv_text: str, reasons: Reasons) -> Rule:
    pages = country.pages or USUAL_PAGES
    words, most = len(cv_text.split()), pages * WORDS_PER_PAGE
    limit = f"No more than {_NUMBERS[pages]} pages"
    if country.pages is None:
        limit += ". Our source gives no limit, so this is a safe general one"
    place = in_sentence(country)
    if words > most:
        # Cutting some of it already earns something.
        share = LENGTH_POINTS * min(1, max(0.25, 2 * (words - most) / most))
        advice = (
            f"About {words:,} words. {_NUMBERS[pages].capitalize()} pages hold about {most:,}, "
            f"so cut about {words - most:,} words."
        )
        reasons.lose(f"Too long for {place}", share, advice)
        if share < LENGTH_POINTS:
            reasons.earn("The length is close", LENGTH_POINTS - share)
        return Rule("Length", f"{limit}. {advice}", IMPROVE)
    if words < FEWEST_WORDS:
        advice = f"Only about {words} words, which is short even for one page."
        reasons.lose("Very short", LENGTH_POINTS, advice)
        return Rule("Length", f"{limit}. {advice}", IMPROVE)
    reasons.earn(f"The length suits {place}", LENGTH_POINTS)
    return Rule("Length", f"{limit}. Yours has about {words:,} words, which should fit.", GOOD)


_NUMBERS = {1: "one", 2: "two", 3: "three", 4: "four"}


def _photo(country: Country, has_picture: bool | None, reasons: Reasons) -> Rule:
    place = in_sentence(country)
    if country.photo == LEAVE_OUT:
        text = "Leave it out, unless the employer asks for one."
        if has_picture is None:
            return Rule("Photo", f"{text} Not checked, because only text was given.", INFO)
        if has_picture:
            reasons.lose(f"There is a picture, and {place} is used to CVs without a photo", PHOTO_POINTS, text)
            return Rule("Photo", f"{text} A picture was found in your CV.", IMPROVE)
        reasons.earn("No photo", PHOTO_POINTS)
        return Rule("Photo", f"{text} None was found.", GOOD)
    text = {
        USUAL: "Most employers expect a professional one at the top. Nobody can make you add it, so it is your choice.",
        OPTIONAL: "Optional. You can add a professional one or leave it out.",
        None: "Our source says nothing about a photo. Add one only if the employer asks.",
    }[country.photo]
    if country.photo == USUAL and has_picture is False:
        text += " None was found in your CV."
    return Rule("Photo", text, INFO)


def _personal_details(country: Country, lines: list[str], reasons: Reasons) -> list[Rule]:
    by_rule: dict[str, dict[str, str]] = {LEAVE_OUT: {}, OPTIONAL: {}, USUAL: {}}
    for key, rule in country.details.items():
        if rule:
            by_rule[rule] |= _DETAILS[key]
    out = by_rule[LEAVE_OUT]
    found = _shown(lines, out | _ALWAYS_LEAVE_OUT)
    advice = f"Leave out {_listed([*out, 'religion', 'any ID or passport number'], 'and')}."
    if found:
        share = min(DETAIL_POINTS, EACH_DETAIL * len(found))
        reasons.lose(f"Personal details that {in_sentence(country)} leaves out", share, "Take these out.", items=found)
        if share < DETAIL_POINTS:
            reasons.earn("Most personal details are left out", DETAIL_POINTS - share)
        rules = [Rule("Personal details", f"{advice} Your CV shows:", IMPROVE, found)]
    else:
        reasons.earn("No personal details that should be left out", DETAIL_POINTS)
        rules = [Rule("Personal details", f"{advice} None were found.", GOOD)]
    if usual := [name for name in by_rule[USUAL] if name != "age"]:
        rules.append(
            Rule("Often included", f"Many CVs give {_listed(usual, 'and')}. It is your choice, and costs no points.", INFO)
        )
    if by_rule[OPTIONAL]:
        rules.append(Rule("Optional", f"You may give {_listed(list(by_rule[OPTIONAL]), 'or')}, but need not.", INFO))
    return rules


def _listed(names: list[str], word: str) -> str:
    return f"{', '.join(names[:-1])} {word} {names[-1]}" if len(names) > 1 else "".join(names)


def _language(country: Country) -> Rule:
    return Rule("Language", country.language or "Write in the language of the job advert.", INFO)


def _consent(country: Country, cv_text: str, reasons: Reasons) -> Rule:
    text = "Add a line that lets the employer process your personal data. Many adverts give the exact words."
    if _CONSENT.search(cv_text):
        reasons.earn("It has a line about personal data", CONSENT_POINTS)
        return Rule("Consent line", "Your CV has a line about personal data, which is expected.", GOOD)
    reasons.lose("No consent line for personal data", CONSENT_POINTS, text)
    return Rule("Consent line", text, IMPROVE)


# --- Finding the country of a job ------------------------------------------

# A company often names its other offices and customers, so a place counts more
# just after words such as "based in", or just before "based" or "(Hybrid)".
_BEFORE_PLACE = re.compile(
    r"\b(?:locations?|located|based|place of work|workplace|our offices? in|"
    r"right to work|work permit|visa|(?:authori[sz]ed|eligible|permitted) to work)\b.{0,25}$",
    re.I,
)
_AFTER_PLACE = re.compile(r"[ -]based\b|.{0,12}\((?:hybrid|remote|on-?site)", re.I)
NEAR_POINTS, TOP_POINTS, OTHER_POINTS = 4, 2, 1
TOP_LINES = 6
FEWEST_POINTS = 2
MOST_LINES = 3  # that count for the same word
# The best country needs this many times the points of the next one.
CLEAR_LEAD = 1.5

# Signs other than a place. Capital letters matter in all of them.
_SIGNS = {
    "GB": r"£(?=\s?\d)",
    "IN": r"₹|\bINR\b|\bLPA\b|\blakhs?\b",
    "US": r"\b401\(?k\)?|\bU\.S\.(?:A\.)?|, (?:NY|TX|WA|MA|NJ|FL|GA|VA|NC|OH|MI|AZ|MN|MD)\b",
    "CA": r"\bC(?:A|DN)?\$(?=\s?\d)|\bCAD\b|, (?:ON|BC|AB|QC)\b",
    "AU": r"\bA(?:U)?\$(?=\s?\d)|\bAUD\b|\bsuperannuation\b|, (?:NSW|VIC|QLD)\b",
    "CH": r"\bCHF\b",
    "SE": r"\bSEK\b",
    "DK": r"\bDKK\b",
    "NO": r"\bNOK\b",
    "PL": r"\bPLN\b",
    "CZ": r"\bCZK\b",
    "HU": r"\bHUF\b",
    "RO": r"\bRON\b",
    "IS": r"\bISK\b",
}
# Places whose name holds the name of another one.
_MIXED_UP = [
    (r"London,? (?:Ontario|ON)\b", "Ontario"),
    (r"(?:Dublin|Athens|Paris),? (?:Ohio|OH|Georgia|GA|Texas|TX|California|CA)\b", "United States"),
    (r"Birmingham,? (?:Alabama|AL)\b", "United States"),
    (r"New South Wales", "Sydney"),
    (r"New England", "United States"),
    (r"New London", "United States"),
    (r"Northern Ireland", "Belfast"),
]


@lru_cache(maxsize=1)
def _place_patterns() -> dict[str, re.Pattern]:
    return {
        country.id: re.compile(
            r"(?<![\w-])(?:%s)(?![\w-])"
            % "|".join(
                re.escape(name)
                for name in sorted((country.name, *country.also, *country.places), key=len, reverse=True)
            )
        )
        for country in countries().values()
    }


def find_country(job: str) -> JobCountry | None:
    """Say where a job is, or nothing if that is not clear."""
    for pattern, instead in _MIXED_UP:
        job = re.sub(pattern, instead, job)
    points: dict[str, int] = {}
    found: dict[str, dict[str, int]] = {}
    for number, line in enumerate(filter(None, map(str.strip, job.splitlines()))):
        usual = TOP_POINTS if number < TOP_LINES else OTHER_POINTS
        for id, pattern in _place_patterns().items():
            words: dict[str, int] = {}
            for match in pattern.finditer(line):
                is_near = _BEFORE_PLACE.search(line[: match.start()]) or _AFTER_PLACE.match(line[match.end() :])
                words[match[0]] = max(words.get(match[0], 0), NEAR_POINTS if is_near else usual)
            if sign := re.search(_SIGNS[id], line) if id in _SIGNS else None:
                words[sign[0].strip(" ,")] = usual
            for word, worth in words.items():
                seen = found.setdefault(id, {})
                seen[word] = seen.get(word, 0) + 1
                if seen[word] <= MOST_LINES:
                    points[id] = points.get(id, 0) + worth
    if not points:
        return None
    best, *others = sorted(points, key=lambda id: -points[id])
    if points[best] < FEWEST_POINTS or (others and points[best] < CLEAR_LEAD * points[others[0]]):
        return None
    words = sorted(found[best], key=lambda word: -found[best][word])
    return JobCountry(best, countries()[best].name, words[:3])


def country_name(code: str) -> str:
    """Return the name for an ISO code, or the same text if it is not a known code."""
    known = countries().get(code.strip().upper())
    return known.name if known else code.strip()
