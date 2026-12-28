"""Offer other formal verbs for the start of a bullet.

This uses a fixed list and no language model, so it is quick, it always gives
the same answer, and it works without Ollama. Only the first words change. The
user chooses, because only they know which verb says what they really did. Verbs
that claim a bigger role, such as "Led", are offered only for a bullet that
already says so.
"""

import re
from collections import Counter
from dataclasses import dataclass

from server import meaning
from server.bullets import Bullet, first_word, score_bullet
from server.rewrite import _OPENING, _by_rules

MOST_VERBS = 5
# More bullets than this with the same first word are worth changing.
MOST_SAME_OPENINGS = 2


@dataclass
class Opening:
    verb: str
    text: str  # the whole bullet with this verb
    score: int


@dataclass
class Choice:
    bullet: int  # from 0
    verbs: list[Opening]


# The verbs that can stand in for each one: first when it is followed by people,
# such as "the sales team", and then by anything else. One list is for both.
_FOR_PEOPLE = {
    "support": "assist enable guide advise serve equip",
    "assist": "support guide advise serve enable",
    "help": "support assist guide advise enable",
    "manage": "supervise direct oversee guide coordinate",
    "lead": "direct supervise guide head oversee",
    "develop": "train coach mentor guide",
    "handle": "assist serve advise support",
    "train": "coach instruct mentor teach guide",
    "serve": "assist support welcome advise",
    "coordinate": "organise direct align guide",
}
_FOR_THINGS = {
    "support": "facilitate coordinate deliver enable administer",
    "assist": "support facilitate coordinate deliver contribute_to",
    "help": "support facilitate coordinate contribute_to",
    "manage": "oversee administer coordinate direct organise control",
    "lead": "direct head oversee steer coordinate",
    "develop": "design build create engineer produce construct",
    "create": "produce design develop build prepare establish",
    "build": "develop create construct produce design assemble",
    "design": "develop create devise plan model",
    "implement": "introduce deploy deliver establish execute",
    "maintain": "administer sustain operate update monitor",
    "provide": "deliver supply offer present issue",
    "prepare": "produce compile draft assemble organise",
    "write": "draft compose author prepare document",
    "use": "apply operate employ work_with",
    "perform": "conduct complete execute carry_out undertake",
    "conduct": "complete perform undertake execute carry_out",
    "handle": "process resolve administer address coordinate",
    "monitor": "track review check inspect assess",
    "analyse": "assess evaluate examine interpret review investigate",
    "test": "verify validate check examine evaluate",
    "ensure": "confirm verify secure guarantee",
    "update": "revise refresh maintain amend",
    "configure": "install set_up deploy customise integrate",
    "install": "deploy configure set_up fit",
    "resolve": "solve address correct rectify fix",
    "coordinate": "organise arrange schedule plan oversee",
    "deliver": "provide complete present produce supply",
    "process": "complete handle record administer verify",
    "review": "assess evaluate examine check audit",
    "run": "operate organise conduct coordinate deliver",
    "make": "create produce prepare build assemble",
    "improve": "enhance strengthen refine upgrade optimise",
    "reduce": "cut lower decrease minimise",
    "increase": "raise grow boost expand",
    "organise": "arrange coordinate plan schedule prepare",
    "plan": "organise schedule prepare arrange design",
    "check": "verify inspect review examine confirm",
    "record": "log document register track enter",
    "deploy": "release launch install implement roll_out",
    "integrate": "connect combine link incorporate unify",
    "apply": "use employ implement",
    "complete": "finish deliver perform conduct execute",
    "produce": "create prepare compile develop generate",
    "collect": "gather compile assemble obtain record",
}
# These include the small word after the verb.
_WITH_WORD = {
    "work with": "collaborate_with partner_with liaise_with cooperate_with engage_with",
    "work on": "contribute_to progress deliver advance develop",
    "collaborate with": "partner_with liaise_with cooperate_with engage_with work_with",
    "liaise with": "consult engage_with collaborate_with correspond_with",
    "communicate with": "liaise_with correspond_with consult engage_with",
    "participate in": "contribute_to engage_in take_part_in support",
    "contribute to": "support participate_in advance assist_with",
    "respond to": "answer address resolve attend_to",
    "deal with": "handle resolve address process",
    "assist with": _FOR_THINGS["assist"],
    "assist in": _FOR_THINGS["assist"],
    "help with": _FOR_THINGS["help"],
}
_FOR_DUTIES = "handle oversee administer coordinate maintain"  # "Responsible for"
# "Streamline" says that something became simpler, so the bullet must say so too.
_SIMPLER = re.compile(r"\b(?:improv|faster|quick|speed|simpl|automat|reduc|efficien|sav|cut)\w*", re.I)
_STREAMLINE = {"support", "manage", "coordinate", "process", "run", "organise", "improve"}
# Verbs that still fit before an action, as in "contributed to preparing".
_BEFORE_ACTIONS = {"support", "contribute_to", "assist_with", "engage_in", "participate_in", "take_part_in"}

_PEOPLE = set(
    """
    team staff user customer client manager colleague student guest patient employee stakeholder
    engineer analyst developer teacher pupil child people member resident starter learner director
    nurse doctor supplier visitor volunteer trainee apprentice department carer family owner
    """.split()
)
_SMALL_WORD = re.compile(r"(?:in|with|on|to|for|by|at|of|from|that)\b", re.I)


# --- Forms of a verb -------------------------------------------------------

_PAST_FORMS = {
    "build": "built", "write": "wrote", "run": "ran", "lead": "led", "teach": "taught",
    "set": "set", "undertake": "undertook", "oversee": "oversaw", "grow": "grew", "cut": "cut",
    "take": "took", "make": "made", "deal": "dealt",
}  # fmt: skip
_DOUBLED = {"plan", "log", "fit", "set", "cut", "run", "control", "equip", "model"}


def _form(phrase: str, form: str) -> str:
    """Return "set up" as "setting up", or "supply" as "supplied"."""
    verb, *rest = phrase.replace("_", " ").split()
    if form == "past":
        verb = _PAST_FORMS.get(verb) or _add_ending(verb, "ed")
    elif form == "ing":
        verb = _add_ending(verb, "ing")
    elif form == "s":
        verb = f"{verb[:-1]}ies" if re.search(r"[^aeiou]y$", verb) else (
            f"{verb}es" if re.search(r"(?:s|x|ch|sh)$", verb) else f"{verb}s"
        )
    return " ".join([verb, *rest])


def _add_ending(verb: str, ending: str) -> str:
    if verb in _DOUBLED:
        return verb + verb[-1] + ending
    if ending == "ed" and re.search(r"[^aeiou]y$", verb):
        return f"{verb[:-1]}ied"
    if verb.endswith("ee"):
        return verb + ending[-1] if ending == "ed" else verb + ending
    if verb.endswith("e"):
        return verb[:-1] + ending
    return verb + ending


def _known_forms() -> dict[str, tuple[str, str]]:
    verbs = {*_FOR_PEOPLE, *_FOR_THINGS, *(key.split()[0] for key in _WITH_WORD)}
    forms = {_form(verb, form): (verb, form) for verb in verbs for form in ("s", "ing", "past", "plain")}
    # American spelling is common in CVs too.
    american = {word.replace("ys", "yz").replace("is", "iz"): known for word, known in forms.items()
                if known[0] in ("analyse", "organise")}
    return american | forms


_FORMS = _known_forms()


def is_known_verb(word: str) -> bool:
    return word.lower() in _FORMS


# --- Choosing --------------------------------------------------------------


def repeated_openings(bullets: list[Bullet]) -> dict[str, list[int]]:
    """Return each first word that starts too many bullets, and which ones, most first."""
    places: dict[str, list[int]] = {}
    for i, bullet in enumerate(bullets):
        if word := first_word(bullet.text).lower():
            places.setdefault(word, []).append(i)
    repeated = {word: where for word, where in places.items() if len(where) > MOST_SAME_OPENINGS}
    return dict(sorted(repeated.items(), key=lambda item: (-len(item[1]), item[0])))


def suggest(bullets: list[str], numbers: list[int]) -> list[Choice]:
    """Offer verbs for some of the bullets, and none that already start two others."""
    used = Counter(first_word(text).lower() for text in bullets)
    return [Choice(i, _verbs(bullets[i], used)) for i in numbers if 0 <= i < len(bullets)]


def _verbs(bullet: str, used: Counter) -> list[Opening]:
    found = []
    for verb in _alternatives(bullet):
        phrase, _, rest = verb.partition("|")
        text = f"{phrase[0].upper()}{phrase[1:]} {rest}"
        if used[phrase.split()[0]] < MOST_SAME_OPENINGS:
            found.append(Opening(phrase[0].upper() + phrase[1:], text, score_bullet(text).score))
    closeness = _closeness(bullet, [item.text for item in found])
    # A verb that scores more comes first, and then the one closest in meaning.
    order = sorted(range(len(found)), key=lambda i: (-found[i].score, -closeness[i], i))
    return [found[i] for i in order[:MOST_VERBS]]


def _alternatives(bullet: str) -> list[str]:
    """Return "phrase|rest of the bullet" for each verb that fits."""
    text = bullet.strip()
    opening = _OPENING.match(text)
    if opening and not opening["help"]:
        # "Responsible for making reports" has its real verb further on.
        direct = _by_rules(text)
        if direct == text:
            return []
        first, _, rest = direct.partition(" ")
        if first in ("Handled", "Applied"):
            verbs = _FOR_DUTIES if first == "Handled" else "apply use employ"
            rest = text[opening.end() :]
            if opening["knowledge"]:
                return []  # knowing something is not doing it
            return [f"{_form(verb, 'past')}|{rest}" for verb in verbs.split()]
        return [f"{first.lower()}|{rest}", *_alternatives(direct)]

    first, _, rest = text.partition(" ")
    if first.lower() not in _FORMS or not rest:
        return []
    verb, form = _FORMS[first.lower()]
    small, _, after = rest.partition(" ")
    if options := _WITH_WORD.get(f"{verb} {small.lower()}"):
        rest = after
    elif _SMALL_WORD.match(rest):
        return []  # such as "Reported to", where another verb would not fit
    else:
        options = (_FOR_PEOPLE if _about_people(rest) else _FOR_THINGS).get(verb) or _FOR_THINGS.get(verb, "")
    if verb == "help" and not _about_people(rest) and _PEOPLE & set(re.findall(r"[a-z]+?(?=s?\b)", rest.lower())):
        return []  # "Helped customers find" needs its second verb
    names = options.split()
    if verb in _STREAMLINE and _SIMPLER.search(rest) and not _about_people(rest):
        names.append("streamline")
    if re.match(r"[a-z]+ing\b", rest):
        names = [name for name in names if name in _BEFORE_ACTIONS]
    return [f"{_form(name, form)}|{rest}" for name in names]


def _about_people(rest: str) -> bool:
    """Tell whether the first thing after the verb is people: "the sales team with reports"."""
    first_part = re.split(r"[,;:]|\b(?:with|in|on|to|for|by|at|of|from|through|using|and|across|during)\b", rest)[0]
    words = re.findall(r"[^\W\d_]+", first_part.lower())
    # The last word counts: "team meetings" are not people.
    return bool(words) and (words[-1] in _PEOPLE or words[-1].removesuffix("s") in _PEOPLE)


def _closeness(bullet: str, texts: list[str]) -> list[float]:
    """Compare each new line with the old one. Without the model, keep the order of the list."""
    if not texts:
        return []
    close = {line: value for line, value, _ in meaning.closest_lines(bullet, "\n".join(texts))}
    return [close.get(" ".join(text.split()), 0.0) for text in texts]
