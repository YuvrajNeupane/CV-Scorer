"""Explain a score as points that were earned and points that were lost.

The points are whole numbers. In each part, the earned points add up to its
score, and the lost points to the rest. What lost points is always named: the
missing skills or tasks, and the bullets with the problem.
"""

from dataclasses import dataclass, field, replace

from server.bullets import Bullet, count_words, first_word, weak_phrases
from server.meaning import SAME_WORK

BAD, CHANGE, GOOD = "bad", "change", "good"

# Losing this many points at once is wrong, and not only worth a change.
BIG_LOSS = 5
# How much of a line to quote, in characters.
_LONGEST_QUOTE = 40
# How many lost and earned items the short summary shows.
MOST_LOST = 4
MOST_EARNED = 3


@dataclass
class Finding:
    level: str
    title: str
    points: int  # negative if they were lost
    reason: str = ""
    items: list[str] = field(default_factory=list)  # exactly what is missing or wrong
    bullets: list[int] = field(default_factory=list)  # the bullets with the problem, from 0
    where: str = ""  # the same bullets in words, from 1
    problem: str = ""  # a short name for the problem, which stays the same


@dataclass
class Part:
    name: str
    score: int
    max: int
    details: list[Finding]


@dataclass
class Reasons:
    """What earned and what lost points, with a share for each of any size."""

    earned: list[tuple[float, Finding]] = field(default_factory=list)
    lost: list[tuple[float, Finding]] = field(default_factory=list)

    def earn(self, title: str, share: float, reason: str = "") -> None:
        self.earned.append((share, Finding(GOOD, title, 0, reason)))

    def lose(
        self,
        title: str,
        share: float,
        reason: str = "",
        items: list[str] | None = None,
        bullets: list[int] | None = None,
        out_of: int = 0,
        problem: str = "",
    ) -> None:
        """Add a problem. The bullets are those that have it, out of all bullets."""
        bullets = sorted(set(bullets or []))
        items = list(dict.fromkeys(items or []))
        finding = Finding(BAD, title, 0, reason, items, bullets, name_bullets(bullets, out_of), problem)
        self.lost.append((share, finding))


def name_bullets(bullets: list[int], out_of: int) -> str:
    """Say which bullets, counting from 1: "Bullets 1 to 3 and 7"."""
    if not bullets:
        return ""
    if len(bullets) == 1:
        return f"Bullet {bullets[0] + 1}"
    if len(bullets) == out_of:
        return "Both bullets" if out_of == 2 else f"All {out_of} bullets"
    runs: list[list[int]] = []
    for number in (index + 1 for index in bullets):
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    names = []
    for run in runs:
        names += [f"{run[0]} to {run[-1]}"] if len(run) > 2 else map(str, run)
    return f"Bullets {_join(names)}"


def _join(names: list[str]) -> str:
    return f"{', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else "".join(names)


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
        replace(finding, level=BAD if points >= BIG_LOSS else CHANGE, points=-points)
        for (_, finding), points in zip(reasons.lost, split(lost, [share for share, _ in reasons.lost]))
    ]
    kept = [
        replace(finding, points=points)
        for (_, finding), points in zip(reasons.earned, split(earned, [share for share, _ in reasons.earned]))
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

# How close a task is to the CV, from 0 to 1, for the CV to say all or some of it.
DESCRIBED = SAME_WORK
PARTLY_DESCRIBED = 0.45


@dataclass
class Task:
    """Something that a job or a role asks for."""

    text: str
    closeness: float
    bullet: int | None  # the closest line of the CV, if that is a bullet


def match_reasons(
    wanted: dict[str, bool],
    found: set[str],
    weights: tuple[float, float],
    skills: float | None,
    similar: float | None,
    skills_share: float,
    meaning_share: float,
    is_job: bool,
    tasks: list[Task],
    bullet_count: int,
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
                    "Only add a skill if you really have it.",
                    items=lacks,
                )
    if similar is not None:
        work = "job" if is_job else "role"
        your_work = "Your work" if similar >= 0.5 else "Some of your work"
        reasons.earn(f"{your_work} sounds like this {work}", meaning_share * similar)
        _lose_tasks(reasons, meaning_share * (1 - similar), tasks, is_job, bullet_count)
    return reasons


def _lose_tasks(reasons: Reasons, share: float, tasks: list[Task], is_job: bool, bullet_count: int) -> None:
    """Name each task that the CV does not describe, or describes only in part."""
    one = "a line in the job description" if is_job else "a usual task"

    def title(count: int, end: str) -> str:
        verb = "is" if count == 1 else "are"
        if is_job:
            return f"{_many(count, 'line')} in this job description {verb} {end}"
        return f"{count} of {len(tasks)} usual tasks for this role {verb} {end}"

    tasks = sorted(tasks, key=lambda task: task.closeness)
    absent = [task for task in tasks if task.closeness < PARTLY_DESCRIBED]
    partly = [task for task in tasks if PARTLY_DESCRIBED <= task.closeness < DESCRIBED]
    gap = sum(DESCRIBED - task.closeness for task in absent + partly)
    if absent:
        reasons.lose(
            title(len(absent), "not described"),
            share * sum(DESCRIBED - task.closeness for task in absent) / gap,
            "Add a bullet for each one that is true for you.",
            items=[_plain(task.text) for task in absent],
        )
    if partly:
        reasons.lose(
            title(len(partly), "only partly described"),
            share * sum(DESCRIBED - task.closeness for task in partly) / gap,
            "Say more about each one that is true for you.",
            items=[
                _plain(task.text) + (f" (closest: bullet {task.bullet + 1})" if task.bullet is not None else "")
                for task in partly
            ],
            bullets=[task.bullet for task in partly if task.bullet is not None],
            out_of=bullet_count,
            problem=f"Closest to {one} that is only partly described",
        )
    if not absent and not partly:
        # Rare: nothing to name, such as a job description that is only a list of skills.
        if tasks or not is_job:
            reasons.lose(f"Your CV does not fully reflect this {'job' if is_job else 'role'}", share)
        else:
            advice = "Paste the full description, with what the person will do."
            reasons.lose("No tasks were found in this job description", share, advice)


def _plain(line: str) -> str:
    return line.strip("•-–*. ")


def _many(count: int, title: str) -> str:
    return f"{count} {title}{'' if count == 1 else 's'}"


# For each check of a bullet: what it did, what it did not do, what helps, and a
# short name for the problem.
_WRITING = {
    "Starts with a strong action verb": (
        "start with a strong verb",
        "do not start with a strong verb",
        "Begin with a word such as Built, Led or Reduced.",
        "No strong first verb",
    ),
    "Says clearly what was done": (
        "say clearly what was done",
        "do not say clearly what was done",
        "Name what you made, ran or fixed.",
        "Not clear what was done",
    ),
    "Shows a result or purpose": (
        "show a result or purpose",
        "do not show a result",
        "Say what changed because of your work.",
        "No result or purpose",
    ),
    "Contains a real number": (
        "contain a real number",
        "have no number",
        "Add a true number, such as how many, how often or how much.",
        "No real number",
    ),
    "Is 10 to 28 words long": (
        "have a good length",
        "are too short or too long",
        "Aim for 10 to 28 words.",
        "Too short or too long",
    ),
    "Avoids weak phrases": (
        "avoid weak phrases",
        "use weak phrases",
        "Say what you did instead.",
        "Weak phrases",
    ),
}


def _what_is_wrong(check: str, bullets: list[Bullet], wrong: list[int]) -> list[str]:
    """Quote what is wrong in the bullets, if there is something to quote."""
    if check == "Starts with a strong action verb":
        return [f"“{word}”" for i in wrong if (word := first_word(bullets[i].text))]
    if check == "Is 10 to 28 words long":
        return [f"Bullet {i + 1} has {_many(count_words(bullets[i].text), 'word')}" for i in wrong]
    if check == "Avoids weak phrases":
        return [f"“{phrase}”" for i in wrong for phrase in weak_phrases(bullets[i].text)]
    return []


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
        does, does_not, advice, problem = _WRITING[checks[0].name]
        points, most = sum(c.points for c in checks), sum(c.out_of for c in checks)
        full = sum(c.points == c.out_of for c in checks)
        if points:
            # Some bullets can earn half of the points without passing.
            some = f"{full} of {_many(len(checks), 'bullet')}" if full else "Some bullets partly"
            reasons.earn(f"{some} {_agree(full, does)}", points)
        if points < most:
            wrong = [i for i, check in enumerate(checks) if check.points < check.out_of]
            reasons.lose(
                f"{len(wrong)} of {_many(len(checks), 'bullet')} {_agree(len(wrong), does_not)}",
                most - points,
                advice,
                items=_what_is_wrong(checks[0].name, bullets, wrong),
                bullets=wrong,
                out_of=len(bullets),
                problem=problem,
            )
    return reasons


def grammar_reasons(score: float, issues: list, bullets: list[Bullet]) -> Reasons:
    reasons = Reasons()
    reasons.earn("Most of the text has no mistakes" if issues else "No mistakes were found", score)
    if issues:
        items, places = [], []
        for issue in issues:
            inside = [
                i
                for i, bullet in enumerate(bullets)
                if issue.text in bullet.text and (bullet.text in issue.line or _plain(issue.line) in bullet.text)
            ]
            places += inside
            better = f"“{issue.text}” → “{issue.suggestions[0]}”" if issue.suggestions else f"“{issue.text}”"
            line = _plain(issue.line)
            short = line if len(line) <= _LONGEST_QUOTE else f"{line[:_LONGEST_QUOTE].rsplit(' ', 1)[0]}…"
            items.append(f"{better} in {name_bullets(inside, 0).lower() if inside else f'“{short}”'}")
        reasons.lose(
            f"{_many(len(issues), 'possible mistake')} in spelling or grammar",
            100 - score,
            "Names and technical words may be right as they are.",
            items=items,
            bullets=places,
            out_of=len(bullets),
            problem="Possible spelling or grammar mistakes",
        )
    return reasons
