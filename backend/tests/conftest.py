import pytest


@pytest.fixture(autouse=True)
def no_real_language_model(monkeypatch):
    """Tests never call Groq, even if a developer has a key in .env."""
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
