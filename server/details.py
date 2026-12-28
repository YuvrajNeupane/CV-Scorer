"""Explain a score as points that were earned and points that were lost.

The points are whole numbers. In each part, the earned points add up to its
score, and the lost points to the rest.
"""

from dataclasses import dataclass, field

from server.bullets import Bullet

BAD, CHANGE, GOOD = "bad", "change", "good"

# Losing this many points at once is wrong, and not only worth a change.
BIG_LOSS = 5
# How many lost and earned items the short summary shows.
MOST_LOST = 4
MOST_EARNED = 3


@dataclass
class Finding:
    level: str
    title: str
    points: int  # negative if they were lost
    reason: str = ""


@dataclass
class Part:
    name: str
    score: int
    max: int
    details: list[Finding]


@dataclass
class Reasons:
    """What earned and what lost points, with a share for each of any size."""

    earned: list[tuple[str, float, str]] = field(default_factory=list)  # title, share, reason
    lost: list[tuple[str, float, str]] = field(default_factory=list)

    def earn(self, title: str, share: float, reason: str = "") -> None:
        self.earned.append((title, share, reason))

    def lose(self, title: str, share: float, reason: str = "") -> None:
        self.lost.append((title, share, reason))


def split(total: int, shares: list[float]) -> list[int]:
    """Split whole points by share, so that they add up to the total exactly.

    Whole points go first, and the rest to the largest fractions.
    """
    whole = sum(shares)
    if not whole:
        return [0] * len(shares)
    exact = [total * share / whole for share in shares]
    points = [int(value + 1e-9) for value in exact]
    order = sorted(range(len(exact)), key=lambda i: (points[i] - exact[i], i))
    for i in order[: total - sum(points)]:
        points[i] += 1
    return points


def make_parts(values: dict[str, tuple[float | None, float, Reasons]]) -> list[Part]:
    """Turn each part's value out of 100, weight and reasons into points.

    A part without a value is left out, and the others share its points.
    """
    known = {name: part for name, part in values.items() if part[0] is not None}
    maxima = split(100, [weight for _, weight, _ in known.values()])
    parts = []
    for (name, (value, _, reasons)), out_of in zip(known.items(), maxima):
        points = int(value * out_of / 100 + 0.5)
        parts.append(Part(name, points, out_of, _findings(reasons, points, out_of - points)))
    return parts


def _findings(reasons: Reasons, earned: int, lost: int) -> list[Finding]:
    gone = [
        Finding(BAD if points >= BIG_LOSS else CHANGE, title, -points, reason)
        for (title, _, reason), points in zip(reasons.lost, split(lost, [x[1] for x in reasons.lost]))
    ]
    kept = [
        Finding(GOOD, title, points, reason)
        for (title, _, reason), points in zip(reasons.earned, split(earned, [x[1] for x in reasons.earned]))
    ]
    # Anything that rounds to nothing has no place in a list of points.
    return [item for item in _biggest_first(gone + kept) if item.points]


def _biggest_first(findings: list[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda item: (item.points > 0, -abs(item.points)))


def summary(parts: list[Part]) -> list[Finding]:
    """Pick the findings that matter most from all parts."""
    findings = _biggest_first([item for part in parts for item in part.details])
    lost = [item for item in findings if item.points < 0]
    earned = [item for item in findings if item.points > 0]
    return lost[:MOST_LOST] + earned[:MOST_EARNED]


# --- The reasons for each part ---------------------------------------------


def match_reasons(
    wanted: dict[str, bool],
    found: set[str],
    weights: tuple[float, float],
    skills: float | None,
    similar: float | None,
    skills_share: float,
    meaning_share: float,
    is_job: bool,
) -> Reasons:
    """Explain a job match, or a match with one of our own profiles.

    The weights are those of a required and of any other skill.
    """
    reasons = Reasons()
    if skills is not None:
        kinds = (
            [(True, "required skill"), (False, "nice-to-have skill")]
            if is_job
            else [(True, "main skill"), (False, "other useful skill")]
        )
        groups = []
        for required, title in kinds:
            names = [name for name, is_required in wanted.items() if is_required == required]
            weight = weights[0] if required else weights[1]
            groups.append((title, weight, sorted(set(names) & found), sorted(set(names) - found)))
        total_found = sum(weight * len(has) for _, weight, has, _ in groups)
        total_missing = sum(weight * len(lacks) for _, weight, _, lacks in groups)
        for title, weight, has, lacks in groups:
            count = len(has) + len(lacks)
            if has:
                reasons.earn(
                    f"{len(has)} of {_many(count, title)} found",
                    skills_share * skills * weight * len(has) / total_found,
                    ", ".join(has),
                )
            if lacks:
                reasons.lose(
                    f"{len(lacks)} of {_many(count, title)} missing",
                    skills_share * (1 - skills) * weight * len(lacks) / total_missing,
                    f"{', '.join(lacks)}. Only add a skill if you really have it.",
                )
    if similar is not None:
        work = "job" if is_job else "role"
        your_work = "Your work" if similar >= 0.5 else "Some of your work"
        reasons.earn(f"{your_work} sounds like this {work}", meaning_share * similar)
        reasons.lose(
            f"Some of the work in this {work} is not described",
            meaning_share * (1 - similar),
            "Describe the tasks that you have really done, and what came of them.",
        )
    return reasons


def _many(count: int, title: str) -> str:
    return f"{count} {title}{'' if count == 1 else 's'}"


# For each check of a bullet: what it did, what it did not do, and what helps.
_WRITING = {
    "Starts with a strong action verb": (
        "start with a strong verb",
        "do not start with a strong verb",
        "Begin with a word such as Built, Led or Reduced.",
    ),
    "Says clearly what was done": (
        "say clearly what was done",
        "do not say clearly what was done",
        "Name what you made, ran or fixed.",
    ),
    "Shows a result or purpose": (
        "show a result or purpose",
        "do not show a result",
        "Say what changed because of your work.",
    ),
    "Contains a real number": (
        "contain a real number",
        "have no number",
        "Add a true number, such as how many, how often or how much.",
    ),
    "Is 10 to 28 words long": (
        "have a good length",
        "are too short or too long",
        "Aim for 10 to 28 words.",
    ),
    "Avoids weak phrases": (
        "avoid weak phrases",
        "use weak phrases",
        "Leave out phrases such as “responsible for”.",
    ),
}


def _agree(count: int, words: str) -> str:
    """Make "do not show a result" fit one bullet: "does not show a result"."""
    if count != 1:
        return words
    verb, rest = words.split(" ", 1)
    return f"{ {'do': 'does', 'have': 'has', 'are': 'is'}.get(verb, verb + 's')} {rest}"


def writing_reasons(bullets: list[Bullet]) -> Reasons:
    reasons = Reasons()
    if not bullets:
        reasons.lose(
            "No bullet points about your work were found",
            1,
            "List what you did in each job as short bullet points.",
        )
        return reasons
    for checks in zip(*(bullet.checks for bullet in bullets)):
        does, does_not, advice = _WRITING[checks[0].name]
        points, most = sum(c.points for c in checks), sum(c.out_of for c in checks)
        full = sum(c.points == c.out_of for c in checks)
        if points:
            # Some bullets can earn half of the points without passing.
            some = f"{full} of {_many(len(checks), 'bullet')}" if full else "Some bullets partly"
            reasons.earn(f"{some} {_agree(full, does)}", points)
        if points < most:
            rest = len(checks) - full
            title = f"{rest} of {_many(len(checks), 'bullet')} {_agree(rest, does_not)}"
            reasons.lose(title, most - points, advice)
    return reasons


def grammar_reasons(score: float, issues: list) -> Reasons:
    reasons = Reasons()
    reasons.earn("Most of the text has no mistakes" if issues else "No mistakes were found", score)
    if issues:
        words = ", ".join(dict.fromkeys(f"“{issue.text}”" for issue in issues))
        reasons.lose(f"{_many(len(issues), 'possible mistake')} in spelling or grammar", 100 - score, words)
    return reasons
