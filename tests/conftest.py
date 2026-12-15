"""Tests never send traces, even when .env has Langfuse keys."""

import pytest

from src.agent import tracing


@pytest.fixture(autouse=True)
def no_tracing(monkeypatch):
    monkeypatch.setattr(tracing, "turn_on", lambda **options: False)
