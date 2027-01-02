"""Keep the scores that the user checked in one file on this computer.

The file holds scores and names only. The CV and the job description are never
written to it. It is a CSV file, so that it opens in Excel.
"""

import csv
from dataclasses import asdict, astuple, dataclass
from datetime import datetime, timedelta
from threading import Lock

from server import config

HEADINGS = ["Checked at", "CV", "Job profile", "Country", "Job", "CV score", "Job match score"]
IN_USE = "The score history could not be saved. If scores.csv is open in Excel, close it."

_lock = Lock()  # the page for Word and the one for Chrome share the file


class HistoryError(Exception):
    """The file cannot be used. The message is safe to show to the user."""


@dataclass
class Check:
    at: str  # the local time, such as 2027-01-02T14:05:00
    cv: str
    profile: str
    country: str
    job: str
    cv_score: int
    job_score: int | None


def read() -> list[Check]:
    """Return the checks, newest last."""
    try:
        with config.HISTORY_PATH.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.reader(file))
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError, csv.Error):
        raise HistoryError(IN_USE) from None
    return [check for row in rows if (check := _check(row))]


def add(cv: str, profile: str, country: str, job: str, cv_score: int, job_score: int | None) -> list[Check]:
    """Save a check unless it repeats the last one, and return all of them."""
    now = datetime.now().replace(microsecond=0)
    new = Check(now.isoformat(), *map(_name, (cv, profile, country, job)), cv_score, job_score)
    with _lock:
        checks = read()
        if checks and _is_same(checks[-1], new, now):
            return checks
        try:
            config.HISTORY_PATH.parent.mkdir(exist_ok=True)
            is_new = not config.HISTORY_PATH.exists()
            # Excel needs the mark that utf-8-sig puts at the start of a new file.
            with config.HISTORY_PATH.open("a", encoding="utf-8-sig" if is_new else "utf-8", newline="") as file:
                writer = csv.writer(file)
                if is_new:
                    writer.writerow(HEADINGS)
                writer.writerow("" if value is None else value for value in astuple(new))
        except OSError:
            raise HistoryError(IN_USE) from None
    return [*checks, new]


def _is_same(last: Check, new: Check, now: datetime) -> bool:
    if {**asdict(last), "at": ""} != {**asdict(new), "at": ""}:
        return False
    return timedelta(0) <= now - datetime.fromisoformat(last.at) < timedelta(minutes=config.SAME_CHECK_MINUTES)


def _name(text: str) -> str:
    """Put a name on one line. Excel would run a name that starts like a formula."""
    return " ".join(text.split()).lstrip("=+-@ ")


def _check(row: list[str]) -> Check | None:
    """Read one line, or leave it out if the user changed it into something else."""
    try:
        at, cv, profile, country, job, cv_score, job_score = row
        return Check(_time(at), cv, profile, country, job, int(cv_score), int(job_score) if job_score else None)
    except ValueError:
        return None


def _time(text: str) -> str:
    return datetime.fromisoformat(text).replace(tzinfo=None).isoformat()
