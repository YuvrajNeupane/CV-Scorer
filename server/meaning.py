"""Compare the meaning of two texts with a small model that runs locally.

This gives a job match some credit when a CV describes the right work in
different words. Everything else still works if the model is not installed.
"""

import logging
import os
import re
from functools import lru_cache
from threading import Lock

from server import config

# These must be set before the libraries load. The model is only ever read from
# the disk, and nothing is sent to Hugging Face.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

logger = logging.getLogger(__name__)

# How similar two sentences are when they are unrelated, and when they describe
# the same work. Scores between these become 0 to 1.
UNRELATED = 0.3
SAME_WORK = 0.6

# The model ignores the end of anything longer than this many words or so.
_WORDS_PER_PIECE = 60

_model = None
_lock = Lock()


def is_available() -> bool:
    return _load() is not None


def _load():
    global _model
    with _lock:
        if _model is None and (config.MODEL_PATH / "model.safetensors").exists():
            try:
                from sentence_transformers import SentenceTransformer
                from transformers.utils import logging as transformers_logging

                transformers_logging.disable_progress_bar()
                _model = SentenceTransformer(
                    str(config.MODEL_PATH), device="cpu", local_files_only=True
                )
            except Exception as error:
                logger.warning("The meaning-match model did not load: %s", type(error).__name__)
        return _model


def similarity(cv_text: str, work: str) -> float | None:
    """Say how well the CV covers the described work, from 0 to 1.

    Each sentence of the work is compared with the closest line in the CV.
    Returns None if the model is missing.
    """
    if _load() is None:
        return None
    pairs = closest_lines(cv_text, work)
    if not pairs:
        return 0.0
    average = round(sum(closeness for _, closeness, _ in pairs) / len(pairs), 3)
    return min(1.0, max(0.0, (average - UNRELATED) / (SAME_WORK - UNRELATED)))


def closest_lines(cv_text: str, work: str) -> list[tuple[str, float, str]]:
    """Return each line of the work, how close the CV comes to it, and with which line.

    The list is empty if there is nothing to compare, or if the model is missing.
    """
    cv_pieces, work_pieces = _pieces(cv_text), _pieces(work)
    if not work_pieces or _load() is None:
        return []
    if not cv_pieces:
        return [(piece, 0.0, "") for piece in work_pieces]
    closeness = _encode(tuple(work_pieces)) @ _encode(tuple(cv_pieces)).T
    return [
        (piece, float(row.max()), cv_pieces[int(row.argmax())])
        for piece, row in zip(work_pieces, closeness)
    ]


def closest_to(cv_text: str, names: list[str]) -> list[float]:
    """Say how close the CV comes to each short name, or return nothing without the model."""
    cv_pieces = _pieces(cv_text)
    if not cv_pieces or _load() is None:
        return []
    return [float(row.max()) for row in _encode(tuple(names)) @ _encode(tuple(cv_pieces)).T]


@lru_cache(maxsize=64)
def _encode(pieces: tuple[str, ...]):
    """Turn lines into numbers. A CV is compared with many roles, so keep the last few."""
    return _load().encode(list(pieces), normalize_embeddings=True, show_progress_bar=False)


def _pieces(text: str) -> list[str]:
    """Split text into lines worth comparing, leaving out repeats."""
    pieces = []
    for line in text.splitlines():
        words = line.lstrip("•-* ").split()
        if len(re.findall(r"[^\W\d_]{2,}", line)) < 3:
            continue  # headings, dates and contact details
        for start in range(0, len(words), _WORDS_PER_PIECE):
            pieces.append(" ".join(words[start : start + _WORDS_PER_PIECE]))
    return list(dict.fromkeys(pieces))
