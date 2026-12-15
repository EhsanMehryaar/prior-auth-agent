"""Optional Langfuse traces: one per case, with a span per step and the prompt, answer and cost of each call.

Off unless turn_on() is called and LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set, so tests
never send anything. The traces hold the full notes and prompts: fine for these synthetic cases, never
for real patient data.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from dotenv import load_dotenv
from langfuse import Langfuse

from src.agent.llm import ENV_FILE

_client: Langfuse | None = None


class _Off:
    """Stands in for a Langfuse observation when tracing is off."""

    def update(self, **_: Any) -> None: ...

    def score_trace(self, **_: Any) -> None: ...


def turn_on(**options: Any) -> bool:
    """Start tracing if the keys are set. Tests pass their own keys and a span_exporter."""
    global _client
    load_dotenv(ENV_FILE)
    if _client is None and (options or (os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY"))):
        _client = Langfuse(**options)
    return _client is not None


def turn_off() -> None:
    """Send what is waiting, then stop."""
    global _client
    if _client:
        _client.shutdown()
    _client = None


@contextmanager
def observe(name: str, as_type: str = "span", **fields: Any) -> Iterator[Any]:
    """Trace the block as a child of the block around it. An exception marks it as an error."""
    if _client is None:
        yield _Off()
        return
    with _client.start_as_current_observation(name=name, as_type=as_type, **fields) as observation:
        yield observation
