"""Check spelling and grammar with LanguageTool, running on this computer.

LanguageTool is a separate Java program. It is started when first needed, on a
free port that only this computer can reach, and stops when Python does.
Everything else still works if it is not installed.
"""

import atexit
import ctypes
import json
import logging
import re
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from difflib import SequenceMatcher
from threading import Lock

from server import config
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


def check(cv_text: str) -> list[Issue] | None:
    """List the mistakes in a CV, or return None if LanguageTool is unavailable."""
    port = start()
    if port is None:
        return None
    lines = join_lines(cv_text)
    # The empty lines keep one bullet from being read as part of the next.
    text = "\n\n".join(lines)
    try:
        matches = _ask(port, text, CHECK_SECONDS)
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

_process: subprocess.Popen | None = None
_port: int | None = None
_starting = False
_lock = Lock()
# Never send a CV through a proxy, whatever the computer's settings say.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def is_installed() -> bool:
    return config.JAVA_PATH.exists() and _jar().exists()


def status() -> str:
    if not is_installed():
        return "not installed"
    if _starting:
        return "starting"
    return "running" if _is_running() else "not running"


def _jar():
    return config.LANGUAGETOOL_PATH / "languagetool-server.jar"


def _is_running() -> bool:
    return _port is not None and _process is not None and _process.poll() is None


def start() -> int | None:
    """Start LanguageTool if it is not running, and return its port."""
    global _process, _port, _starting
    with _lock:
        if _is_running():
            return _port
        if not is_installed():
            return None
        _starting, _port = True, None
        try:
            port = _free_port()
            _process = subprocess.Popen(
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
                cwd=config.LANGUAGETOOL_PATH,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            _stop_with_python(_process)
            if _wait_until_ready(port):
                _port = port
            else:
                stop()
                logger.warning("The grammar checker did not start.")
        except OSError as error:
            logger.warning("The grammar checker did not start: %s", type(error).__name__)
        finally:
            _starting = False
        return _port


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_until_ready(port: int) -> bool:
    deadline = time.monotonic() + START_SECONDS
    while time.monotonic() < deadline and _process.poll() is None:
        try:
            # The first check is slow, so it is done here with a dummy text.
            _ask(port, "This is a test.", deadline - time.monotonic())
            return True
        except (OSError, ValueError):
            time.sleep(0.25)
    return False


def _ask(port: int, text: str, seconds: float) -> list[dict]:
    data = urllib.parse.urlencode(
        {
            "language": "en-GB",
            "text": text,
            "disabledCategories": _SKIP_CATEGORIES,
            "disabledRules": _SKIP_RULES,
        }
    ).encode()
    # Not "localhost", because Windows then loses two seconds trying IPv6 first.
    url = f"http://127.0.0.1:{port}/v2/check"
    with _opener.open(url, data, timeout=max(1, seconds)) as response:
        return json.load(response)["matches"]


def stop() -> None:
    global _port
    _port = None
    if _process is not None and _process.poll() is None:
        _process.kill()
        _process.wait()


atexit.register(stop)

_job = None  # must stay open for as long as Python runs


def _stop_with_python(process: subprocess.Popen) -> None:
    """Ask Windows to end LanguageTool even if Python is closed suddenly."""
    global _job
    if sys.platform != "win32":
        return

    class Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [
            ("times", ctypes.c_int64 * 2),
            ("flags", ctypes.c_uint32),
            ("sizes", ctypes.c_size_t * 2),
            ("active", ctypes.c_uint32),
            ("affinity", ctypes.c_size_t),
            ("classes", ctypes.c_uint32 * 2),
            ("io", ctypes.c_uint64 * 6),
            ("memory", ctypes.c_size_t * 4),
        ]

    kill_on_close, extended_limits = 0x2000, 9
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    if _job is None:
        _job = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
        limits = Limits(flags=kill_on_close)
        kernel.SetInformationJobObject(
            _job, extended_limits, ctypes.byref(limits), ctypes.sizeof(limits)
        )
    kernel.AssignProcessToJobObject(_job, ctypes.c_void_p(int(process._handle)))
