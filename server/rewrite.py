"""Suggest a better wording for a bullet, with Ollama running on this computer.

A language model can make things up, so its answer is never trusted. Each
suggestion is checked word by word against the original, and anything that was
not there is refused. The same scorer as for the CV then picks the best one.
"""

import json
import logging
import os
import re
from dataclasses import dataclass, field

from server import config, processes
from server.bullets import MAX_SCORE, NUMBER, RESULT_VERBS, Bullet, score_bullet, strong_verb
from server.keywords import find_skills, written_as

logger = logging.getLogger(__name__)

CANDIDATES = 3
GOOD_SCORE = 8  # CvPanel.tsx calls a bullet strong from here
ANSWER_SECONDS = 180


@dataclass
class Rewrite:
    old_text: str
    old_score: int
    new_text: str | None
    new_score: int | None
    message: str
    why: list[str] = field(default_factory=list)  # what is better than the original
    missing: list[str] = field(default_factory=list)  # names of checks it does not pass


class Unavailable(Exception):
    """Ollama cannot be used. The message is safe to show to the user."""


def improve(bullet: str, job_description: str = "") -> Rewrite:
    """Suggest the best of a few wordings that add no facts, even if it is not perfect."""
    old = score_bullet(bullet)
    if not old.text or old.score == MAX_SCORE:
        return Rewrite(old.text, old.score, None, None, "This bullet does not need a rewrite.")

    # The job only says which words of the bullet to stress. Its own words are
    # never shown to the model, so they cannot end up in the CV.
    stress = sorted(find_skills(bullet) & find_skills(job_description))
    messages = [
        {"role": "system", "content": _INSTRUCTIONS},
        *_EXAMPLES,
        {"role": "user", "content": _request(old.text, stress)},
    ]
    choices = _candidates(old, messages)
    # Our own version comes last, so it is used only if it is better than the rest.
    choices.append(_safe_choice(old.text, _by_rules(old.text)))
    best = max(filter(None, choices), key=_rank, default=None)

    if best is None or best.score < old.score:
        return Rewrite(
            old.text,
            old.score,
            None,
            None,
            "None of the suggestions was better than your own line.",
            missing=_missing(old),
        )
    return Rewrite(
        old.text, old.score, best.text, best.score, _advice(best.text), _why(old, best), _missing(best)
    )


def _rank(choice: Bullet) -> tuple[int, bool]:
    """Compare scores, and prefer a direct start between equal ones."""
    return choice.score, not _OPENING.match(choice.text)


def _candidates(old: Bullet, messages: list[dict[str, str]]) -> list[Bullet | None]:
    """Ask the model for up to three versions, and score each. None is a refused one."""
    # Without a real number of its own, no version can score more than this. The
    # first of equal versions wins, so asking for more would change nothing.
    most = GOOD_SCORE if "Contains a real number" in _missing(old) else MAX_SCORE
    choices: list[Bullet | None] = []
    for seed in range(CANDIDATES):
        try:
            answer = _ask_model(messages, seed)
        except Unavailable:
            if not choices:
                raise
            break  # what there is may be good enough
        choices.append(_safe_choice(old.text, answer))
        if choices[-1] and _rank(choices[-1]) >= (most, True):
            break
    return choices


def _safe_choice(old: str, answer: str) -> Bullet | None:
    text = _make_safe(old, answer)
    return score_bullet(text) if text and _words(text) != _words(old) else None


def _missing(bullet: Bullet) -> list[str]:
    return [check.name for check in bullet.checks if check.points < check.out_of]


def _why(old: Bullet, new: Bullet) -> list[str]:
    """Say in a few words what is better, from the checks and never from the model."""
    failed, passed = set(_missing(old)), {check.name for check in new.checks} - set(_missing(new))
    better = failed & passed
    reasons = []
    first = new.text.split()[0].strip(",.")
    opening = _OPENING.match(old.text)
    if "Starts with a strong action verb" in better:
        reasons.append(f'Starts with a strong verb, "{first}"')
    if opening and not new.text.startswith(opening[0]):
        reasons.append(f'Drops "{opening[0].strip()}"')
    elif "Avoids weak phrases" in better:
        reasons.append("Drops a weak phrase")
    if "Shows a result or purpose" in better:
        reasons.append("Adds a result for you to complete" if "[" in new.text else "Shows a result")
    elif re.search(r"\[(?:x%|number)\]", new.text, re.I):
        reasons.append("Adds a gap for your real number")
    if "[tool]" in new.text:
        reasons.append("Adds a gap for the tool you used")
    if "Is 10 to 28 words long" in better:
        reasons.append("Has a better length")
    if "Says clearly what was done" in better:
        reasons.append("Says more clearly what was done")
    return reasons[:3] or ["Uses clearer wording"]


def _advice(text: str) -> str:
    if "[" in text:
        return "Replace the parts in [brackets] with your own facts before you use this."
    return "Check that this is still true before you use it."


# --- Turning an answer into a safe suggestion ------------------------------

_RESULT_AT_END = re.compile(
    r",? (?:and |thereby |thus )?(?:resulting in|leading to|(?:improv|increas|reduc|enhanc|boost|ensur|"
    r"enabl|achiev|optimis|optimiz|streamlin|accelerat|sav|cutt|rais|minimis|minimiz)ing)\b[^,]*$",
    re.I,
)


def _make_safe(old: str, answer: str) -> str | None:
    """Return the answer with a result to fill in, or None if it changes the facts."""
    text = _tidy(answer, old)
    choices = [text]
    if "Shows a result or purpose" in _missing(score_bullet(old)):
        # Often the model invented only the result, so also try the line without it.
        choices.append(_tidy(_RESULT_AT_END.sub("", text.rstrip(".")), old))
    for choice in map(_add_result, choices):
        if find_problem(old, choice) is None:
            return choice
    return None


def _tidy(answer: str, original: str) -> str:
    text = re.sub(r"\s+", " ", answer).strip().strip("\"•-* ")
    text = re.sub(r"\[x ?%\]", "[X%]", text, flags=re.I).rstrip(".")
    return f"{text}." if text and original.endswith(".") else text


def _add_result(text: str) -> str:
    if not text or "Shows a result or purpose" not in _missing(score_bullet(text)):
        return text
    line = text.rstrip(".")
    return f"{line}, improving [task] by [X%]{text[len(line):]}"


_OPENING = re.compile(
    r"(?:i )?(?:(?:am|was|were|have|having|had|has|with|good|strong|solid|sound|extensive|excellent|"
    r"practical|working|proven|hands[- ]on|gained|built|developed|acquired) )*"
    r"(?:(?P<experience>experienced?)(?: (?:in|with|of|on|using))? |(?P<knowledge>knowledge|understanding) of |"
    r"(?P<duty>responsible for|in charge of|tasked with|duties included?|worked on) |"
    r"(?P<help>helped(?: with| to| in)?|assisted(?: with| in)|involved in|participated in) )",
    re.I,
)
_PAST = {
    "building": "built", "writing": "wrote", "running": "ran", "making": "made", "teaching": "taught",
    "leading": "led", "taking": "took", "keeping": "kept", "selling": "sold", "giving": "gave",
    "holding": "held", "meeting": "met", "dealing": "dealt", "setting": "set", "doing": "completed",
    "looking": "looked", "using": "used", "working": "worked", "handling": "handled",
    "supporting": "supported", "debugging": "debugged", "coding": "coded", "studying": "studied",
}  # fmt: skip
# One or more actions at the start, such as "designing, building and testing".
# Only in small letters, because "Spring Boot" is not an action.
_ACTIONS = re.compile(r"[a-z]+ing(?:, [a-z]+ing)*(?:,? and [a-z]+ing)?(?= )")


def _by_rules(old: str) -> str:
    """Reword a bullet without a language model: a direct verb, and the same facts."""
    text = re.sub(r"\bvarious |,? (?:etc|and so on)\b\.?", "", old)
    opening = _OPENING.match(text)
    if not opening:
        return text
    rest = text[opening.end() :]
    if opening["help"]:
        return f"Supported {rest}"
    if opening["knowledge"]:
        return f"Applied {opening['knowledge'].lower()} of {rest}"

    actions = _ACTIONS.match(rest)
    if actions:
        others = rest[actions.end() :]
        before_details = re.split(r"\b(?:using|including|for|by|with|through)\b", others)[0]
        past = re.sub(r"\w+ing", lambda word: _past(word[0]) or "?", actions[0])
        # "Built pages and writing tests" would be wrong, so then leave it.
        if "?" not in past and not re.search(r"(?:,| and) \w+ing\b", before_details):
            return past[0].upper() + past[1:] + others
    if re.match(r"[a-z]+ing ", rest):
        return text
    return f"{'Applied' if opening['experience'] else 'Handled'} {rest}"


def _past(action: str) -> str | None:
    """Return "designed" for "designing", or None if it may not be an action."""
    action = action.lower()
    if action in _PAST or not strong_verb(action):
        return _PAST.get(action)
    stem = action[:-3]
    return f"{stem[:-1]}ied" if re.search(r"[^aeiou]y$", stem) else f"{stem}ed"


# --- What the model is told ------------------------------------------------

PLACEHOLDERS = ("[X%]", "[number]", "[task]", "[team]", "[tool]")

_INSTRUCTIONS = f"""You are a professional CV writer. You improve one bullet point. Write in British English.

Structure: strong verb + the task or problem + how it was done (tools or method) + measurable result.

Rules:
- Use only facts from the original bullet. Never add a number, tool, skill, employer or result.
- Keep every number, name and tool from the original.
- Reuse the words of the original. No buzzwords and no filler.
- Start with a verb in the past tense that says what the person did. "Having experience in developing" becomes "Developed", "in charge of ordering" becomes "Ordered", and "ran" stays "Ran". If the original names no action, use Built, Created, Produced, Prepared, Maintained or Completed.
- Never start with Experience, Having, Gained or Responsible.
- Never claim a bigger role. If the person helped or supported, say so. Only write Led or Managed if the original says it.
- Where a fact is missing, use a placeholder: {", ".join(PLACEHOLDERS)}. Use no other brackets.
- If the original shows no result, end with one of these, whichever suits the work: , improving [task] by [X%] / , increasing [task] by [X%] / , reducing [task] by [X%]
- Write one precise sentence of 20 to 28 words. If the original has few facts, write fewer words and do not pad.
"""


def _request(bullet: str, stress: list[str]) -> str:
    text = f"Original: {bullet}"
    if stress:
        text += f"\nPut these near the start: {', '.join(stress)}"
    return text


def _example(before: str, after: str) -> list[dict[str, str]]:
    return [
        {"role": "user", "content": _request(before, [])},
        {"role": "assistant", "content": json.dumps({"bullet": after})},
    ]


_EXAMPLES = [
    *_example(
        "Responsible for making Power BI reports.",
        "Built Power BI reports for [team], reducing [task] by [X%].",
    ),
    *_example(
        "Having experience in developing mobile apps using Kotlin, Swift and Firebase, with offline storage for field staff.",
        "Developed mobile apps with offline storage for field staff using Kotlin, Swift and Firebase, reducing [task] by [X%].",
    ),
    *_example(
        "Helped with stock checks in the warehouse",
        "Supported stock checks in the warehouse using [tool], improving [task] by [X%]",
    ),
]


def _ask_model(messages: list[dict[str, str]], seed: int) -> str:
    """Ask for one version. The first is the likeliest wording, and the others differ from it."""
    if ollama.status() == "not installed":
        raise Unavailable("Ollama is not installed. Run: python scripts/download_ollama.py")
    if status() == "not installed":
        raise Unavailable(
            f"The language model {config.REWRITE_MODEL} is not downloaded. "
            "Run: python scripts/download_ollama.py"
        )
    port = ollama.start()
    if port is None:
        raise Unavailable(
            "Ollama is installed but did not start. Close the CV Scorer window and open start.cmd again."
        )
    request = {
        "model": config.REWRITE_MODEL,
        "messages": messages,
        "stream": False,
        "think": False,
        "keep_alive": "5m",
        "format": {
            "type": "object",
            "properties": {"bullet": {"type": "string"}},
            "required": ["bullet"],
        },
        "options": {
            "temperature": 0.7 if seed else 0,
            "seed": seed,
            "num_ctx": 2048,
            "num_predict": 200,
        },
    }
    try:
        answer = processes.ask(port, "/api/chat", json.dumps(request).encode(), ANSWER_SECONDS)
    except (OSError, ValueError) as error:
        logger.warning("The rewrite failed: %s", type(error).__name__)
        raise Unavailable(
            "The language model did not answer. The computer may be short of memory."
        ) from None
    try:
        return str(json.loads(answer["message"]["content"])["bullet"])
    except (KeyError, TypeError, ValueError):
        return ""  # it broke off or ignored the format, which is refused later


# --- Refusing invented facts -----------------------------------------------

# Words that join facts together without adding any.
_LINKING = set(
    """
    a an the and or of for to in on at by with from into through across using via per each every
    all as that which who while when where during after before within between both then than so
    their its this these those it them is are was were be been have has had also including
    use used
    """.split()
)
# Verbs that only say something was made, done or looked after. They must be in
# the past tense, because "processes" and "builds" can also be things.
_NEUTRAL_VERBS = set(
    """
    built created produced prepared compiled completed delivered provided maintained organised
    organized performed handled developed applied
    """.split()
)
_SUPPORTING = re.compile(
    r"\b(?:help|assist|support|contribut|participat|shadow|involved in|part of|member of)\w*", re.I
)
_LEADING = re.compile(r"\bleading (?:an?|the|teams?|\d+)\b", re.I)
_KNOWING = re.compile(r"\b(?:knowledge|understanding|awareness|familiar\w*|exposure)\b", re.I)
_NEGATIVE = re.compile(r"\b(?:no|not|never|without|\w+n['’]t)\b", re.I)
# Words of the original that a better version may drop.
_FILLER = set(
    """
    responsible responsibility duty duties include included including various general daily etc
    make making made do doing did done work worked working task tasks thing things stuff help
    helped helping with tasked charge involved several many lot lots good my i we our
    experience experienced having hands-on hands gained strong solid sound extensive excellent
    practical proven such
    """.split()
)
KEPT_SHARE = 0.6


def find_problem(old: str, new: str) -> str | None:
    """Say why a suggestion must be refused, or return None if it is safe."""
    if not new:
        return "There was no bullet."
    for placeholder in re.findall(r"\[[^\]]*\]?", new):
        if placeholder not in PLACEHOLDERS and placeholder not in old:
            return f"{placeholder} is not one of the placeholders."
    plain = re.sub(r"\[[^\]]*\]", " | ", new)

    old_words, new_words = _words(old), _words(plain)
    old_stems = {_stem(word) for word in old_words}

    for word in new_words:
        if _is_number(word) and word not in old_words:
            return f"The number {word} is not in the original."
    added_skills = find_skills(plain) - find_skills(old)
    if added_skills:
        return f"{sorted(added_skills)[0]} is not in the original."

    helped = _SUPPORTING.search(old)
    if helped and not _SUPPORTING.search(plain):
        return "The person helped or supported. Say so, and do not claim the whole job."
    if _KNOWING.search(old) and not _KNOWING.search(plain):
        return "The original only says the person knows it. Keep that meaning."
    for word in new_words:
        if word in _LINKING or _stem(word) in old_stems:
            continue
        if helped and _SUPPORTING.fullmatch(word):
            continue
        if word == "led" and _LEADING.search(old):
            continue
        verb = strong_verb(word)
        if verb in RESULT_VERBS:
            # A result that is not in the original needs a gap for the real one.
            after = new.lower().split(word, 1)[-1]
            if re.search(r"\[(?:x%|number)\]", after):
                continue
            return f"The original does not say {word}. Add [X%] after it."
        if word not in _NEUTRAL_VERBS:
            return f"The word {word} is not in the original."

    # Nothing important may be lost either.
    new_stems = {_stem(word) for word in new_words}
    for word in old_words:
        if _is_number(word) and word not in new_words:
            return f"The number {word} is missing."
    for skill in sorted(find_skills(old) - find_skills(plain)):
        # "Ordering supplies" and "ordered supplies" are the same skill.
        words = [word for name in written_as(skill, old) for word in _words(name)]
        if any(_stem(word) not in new_stems for word in words if word not in _LINKING):
            return f"{skill} is missing."
    for name in re.findall(r"(?<=[\w,] )[A-Z][\w&-]+", old):
        if _stem(name.lower()) not in new_stems:
            return f"{name} is missing."
    if _NEGATIVE.search(old) and not _NEGATIVE.search(plain):
        return "The original says not or without. Keep that meaning."
    facts = {_stem(word) for word in old_words if word not in _LINKING | _FILLER}
    if facts and len(facts & new_stems) < KEPT_SHARE * len(facts):
        return "Too much of the original is missing."
    return None


def _words(text: str) -> list[str]:
    """Split text into lower-case words, keeping numbers such as £1,200 whole."""
    found = re.findall(r"[£$€]?\d[\d,.]*[%+]?\w*|[^\W\d_][\w'’+#]*", text.lower())
    return [re.sub(r"['’]s?$", "", word.rstrip(".,")) for word in found]


def _is_number(word: str) -> bool:
    return bool(re.search(r"\d", word) or NUMBER.fullmatch(word)) or word in ("one", "half")


# Words that mean the same. "Led" is left out, because "leads" and "leading" are often not about leading people.
_SAME = {
    "built": "build", "wrote": "write", "written": "write", "ran": "run", "made": "make",
    "taught": "teach", "took": "take", "taken": "take", "kept": "keep", "sold": "sell",
    "gave": "give", "given": "give", "held": "hold", "met": "meet", "dealt": "deal",
    "multiple": "several",
}  # fmt: skip


def _stem(word: str) -> str:
    """Reduce a word so that report, reports, reported and reporting are equal."""
    word = _SAME.get(word, word)
    word = re.sub(r"iz(?=e|ing|ation)", "is", word)
    if len(word) > 4 and word.endswith(("ies", "ied")):
        return f"{word[:-3]}y"
    # Plurals first, so that "meetings" ends up the same as "meeting".
    for endings in (("es", "s"), ("ing", "ed", "e")):
        for ending in endings:
            if word.endswith(ending) and len(word) - len(ending) >= 3 and not word.endswith("ss"):
                word = word[: -len(ending)]
                break
    if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "sl":
        word = word[:-1]
    return word


# --- Running Ollama --------------------------------------------------------

START_SECONDS = 60


def _command(port: int) -> processes.Command:
    # Leave out the user's own Ollama settings, such as one that logs prompts.
    environment = {
        name: value for name, value in os.environ.items() if not name.upper().startswith("OLLAMA_")
    }
    environment |= {
        "OLLAMA_HOST": f"127.0.0.1:{port}",
        "OLLAMA_MODELS": str(config.OLLAMA_DATA_PATH / "models"),
        "OLLAMA_NO_CLOUD": "1",
        "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_MAX_LOADED_MODELS": "1",
        # Ollama keeps a few files of its own in the user's folder. This puts
        # them in the project instead.
        "USERPROFILE": str(config.OLLAMA_DATA_PATH),
        "HOME": str(config.OLLAMA_DATA_PATH),
    }
    return processes.Command(
        [str(config.OLLAMA_PATH / "ollama.exe"), "serve"], config.OLLAMA_PATH, environment
    )


ollama = processes.Program(
    name="Ollama",
    is_installed=lambda: (config.OLLAMA_PATH / "ollama.exe").exists(),
    command=_command,
    is_ready=lambda port, seconds: processes.ask(port, "/api/version", None, seconds),
    start_seconds=START_SECONDS,
)


def status() -> str:
    name, _, tag = config.REWRITE_MODEL.partition(":")
    model = config.OLLAMA_DATA_PATH / "models/manifests/registry.ollama.ai/library" / name / tag
    return ollama.status() if model.exists() else "not installed"
