import pytest

from server import config, grammar


@pytest.fixture(autouse=True)
def without_grammar(request, monkeypatch):
    """Leave LanguageTool out, because it is slow to start.

    The tests in test_grammar.py use the real one.
    """
    if request.module.__name__ != "test_grammar":
        monkeypatch.setattr(grammar, "check", lambda cv_text, language="en-GB": None)


@pytest.fixture(autouse=True)
def own_history(monkeypatch, tmp_path):
    """Keep the tests away from the user's own scores."""
    monkeypatch.setattr(config, "HISTORY_PATH", tmp_path / "history" / "scores.csv")
