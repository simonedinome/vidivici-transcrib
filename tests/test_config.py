import pytest

from tiktok_transcriber.config import MissingKeyError, require_env


def test_require_env_returns_stripped_value(monkeypatch):
    monkeypatch.setenv("X_KEY", " abc ")
    assert require_env("X_KEY") == "abc"


def test_require_env_missing_raises(monkeypatch):
    monkeypatch.delenv("X_KEY", raising=False)
    with pytest.raises(MissingKeyError, match="X_KEY"):
        require_env("X_KEY")
