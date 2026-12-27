import pytest

from server import grammar


@pytest.fixture(autouse=True)
def without_grammar(request, monkeypatch):
    """Leave LanguageTool out, because it is slow to start.

    The tests in test_grammar.py use the real one.
    """
    if request.module.__name__ != "test_grammar":
        monkeypatch.setattr(grammar, "check", lambda cv_text: None)
