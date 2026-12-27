"""Suggest a better wording for a bullet, with Ollama running on this computer.

A language model can make things up, so its answer is never trusted. Each
suggestion is checked word by word against the original, and anything that was
not there is refused.
"""

import json
import logging
import os
import re
from dataclasses import dataclass

from server import config, processes
from server.bullets import MAX_SCORE, NUMBER, RESULT_VERBS, score_bullet, strong_verb
from server.keywords import find_skills

logger = logging.getLogger(__name__)

ATTEMPTS = 2
ANSWER_SECONDS = 180


@dataclass
class Rewrite:
    old_text: str
    old_score: int
    new_text: str | None
    new_score: int | None
    message: str


class Unavailable(Exception):
    """Ollama cannot be used. The message is safe to show to the user."""


def improve(bullet: str, job_description: str = "") -> Rewrite:
    """Suggest a wording that scores higher and adds no facts, if there is one."""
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
    for _ in range(ATTEMPTS):
        answer = _ask_model(messages)
        text = _tidy(answer, old.text)
        problem = find_problem(old.text, text)
        if problem is None:
            new = score_bullet(text)
            if new.score > old.score:
                return Rewrite(
                    old.text, old.score, new.text, new.score, _advice(new.text)
                )
            lost = [check.name.lower() for check in new.checks if check.points < check.out_of]
            problem = f"It is not better than the original. Still missing: {', '.join(lost)}."
        messages += [
            {"role": "assistant", "content": json.dumps({"bullet": answer})},
            {"role": "user", "content": f"Not accepted. {problem} Try again."},
        ]
    return Rewrite(old.text, old.score, None, None, "No better version was found.")


def _advice(text: str) -> str:
    if "[" in text:
        return "Replace the parts in [brackets] with your own facts before you use this."
    return "Check that this is still true before you use it."


def _tidy(answer: str, original: str) -> str:
    text = re.sub(r"\s+", " ", answer).strip().strip("\"•-* ")
    text = text.rstrip(".")
    return f"{text}." if original.endswith(".") else text


# --- What the model is told ------------------------------------------------

PLACEHOLDERS = ("[add your number]", "[add your result]", "[task]", "[team]", "[tool]")

_INSTRUCTIONS = f"""You improve one bullet point from a CV. Write in British English.

Structure: strong verb + what was done + tool or method + result.

Rules:
- Use only facts from the original bullet. Never add a number, tool, skill, employer or result.
- Keep every number, name and tool from the original.
- Reuse the words of the original. Do not swap them for fancier ones.
- Start with a verb in the past tense. Use the action in the original if there is one: "in charge of ordering" becomes "Ordered", and "ran" stays "Ran". Otherwise use Built, Created, Produced, Prepared, Maintained or Completed.
- Never claim a bigger role. If the person helped or supported, say so. Only write Led or Managed if the original says it.
- Where a fact is missing, use a placeholder: {", ".join(PLACEHOLDERS)}. Use no other brackets.
- If the original shows no result, end with one of these, whichever suits the work: , improving [task] by [add your number] / , increasing [task] by [add your number] / , reducing [task] by [add your number]
- Write 10 to 28 words in one sentence.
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
        "Built Power BI reports for [team], reducing [task] by [add your number].",
    ),
    *_example(
        "Was in charge of checking invoices for 5 shops",
        "Checked invoices for 5 shops using [tool], reducing [task] by [add your number]",
    ),
    *_example(
        "Helped with stock checks in the warehouse",
        "Supported stock checks in the warehouse using [tool], improving [task] by [add your number]",
    ),
]


def _ask_model(messages: list[dict[str, str]]) -> str:
    if status() == "not installed":
        raise Unavailable(
            "Suggested rewrites are not installed. Run: python scripts/download_ollama.py"
        )
    port = ollama.start()
    if port is None:
        raise Unavailable("Ollama did not start, so rewrites are not available.")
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
        "options": {"temperature": 0, "seed": 1, "num_ctx": 2048, "num_predict": 150},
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
    organized performed handled
    """.split()
)
_SUPPORTING = re.compile(
    r"\b(?:help|assist|support|contribut|participat|shadow|involved in|part of|member of)\w*", re.I
)
_NEGATIVE = re.compile(r"\b(?:no|not|never|without|\w+n['’]t)\b", re.I)
# Words of the original that a better version may drop.
_FILLER = set(
    """
    responsible responsibility duty duties include included including various general daily etc
    make making made do doing did done work worked working task tasks thing things stuff help
    helped helping with tasked charge involved several many lot lots good my i we our
    """.split()
)
KEPT_SHARE = 0.6


def find_problem(old: str, new: str) -> str | None:
    """Say why a suggestion must be refused, or return None if it is safe."""
    if not new:
        return "There was no bullet."
    for placeholder in re.findall(r"\[[^\]]*\]?", new):
        if placeholder.lower() not in PLACEHOLDERS and placeholder not in old:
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
    for word in new_words:
        if word in _LINKING or _stem(word) in old_stems:
            continue
        if helped and _SUPPORTING.fullmatch(word):
            continue
        verb = strong_verb(word)
        if verb in RESULT_VERBS:
            # A result that is not in the original needs a gap for the real one.
            after = new.lower().split(word, 1)[-1]
            if re.search(r"\[add your (?:number|result)\]", after):
                continue
            return f"The original does not say {word}. Add [add your number] after it."
        if word not in _NEUTRAL_VERBS:
            return f"The word {word} is not in the original."

    # Nothing important may be lost either.
    new_stems = {_stem(word) for word in new_words}
    for word in old_words:
        if _is_number(word) and word not in new_words:
            return f"The number {word} is missing."
    lost_skills = find_skills(old) - find_skills(plain)
    if lost_skills:
        return f"{sorted(lost_skills)[0]} is missing."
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


def _stem(word: str) -> str:
    """Reduce a word so that report, reports, reported and reporting are equal."""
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
