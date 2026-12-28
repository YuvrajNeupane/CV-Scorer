"""Pick the roles that a CV could be for, before the rules score them.

Two things suggest a role: a job title in the CV, and the small meaning model,
which compares the CV with the name of every role. They only make the list
shorter. The fit in percent always comes from the rules in score.py. The large
language model is never asked, because it is slow and does not always give the
same answer.
"""

from collections import Counter

from server import meaning
from server.keywords import Profile, profiles, title_in

# How many roles the meaning model may suggest.
MOST_SUGGESTED = 8


def likely_roles(cv_text: str) -> list[Profile]:
    """Return the roles worth scoring, or all of them if nothing narrows them down."""
    everything = list(profiles().values())
    titled = [profile for profile in everything if title_in(profile, cv_text)]
    closest = _closest(cv_text, everything)[:MOST_SUGGESTED]
    if not closest:
        return everything  # the meaning model is missing, so let the rules decide
    return list({profile.id: profile for profile in [*titled, *closest]}.values())


def likely_field(cv_text: str) -> str:
    """Return the field that most of the closest roles are in, such as "Data"."""
    titled = [profile for profile in profiles().values() if title_in(profile, cv_text)]
    closest = _closest(cv_text, list(profiles().values()))[:3]
    fields = Counter(profile.field for profile in [*titled, *closest])
    return fields.most_common(1)[0][0] if fields else ""


def _closest(cv_text: str, choices: list[Profile]) -> list[Profile]:
    """Order the roles by how close the CV comes to their names."""
    names = [f"{profile.name}, {profile.field}" for profile in choices]
    close = meaning.closest_to(cv_text, names)
    order = sorted(range(len(close)), key=lambda i: (-round(close[i], 3), choices[i].id))
    return [choices[i] for i in order]
