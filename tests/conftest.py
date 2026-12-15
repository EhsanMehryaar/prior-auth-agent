"""Tests never send traces or use a real API key, even when .env has them."""

import pytest

from src.agent import tracing


@pytest.fixture(autouse=True)
def no_tracing(monkeypatch):
    monkeypatch.setattr(tracing, "turn_on", lambda **options: False)


@pytest.fixture(autouse=True)
def fake_api_key(monkeypatch):
    """The Claude client won't start without a key, and CI has none."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
