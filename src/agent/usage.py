"""What each call to Claude took: tokens, time and cost.

with collect() as calls:
    ...  # every Claude call made in here is added to calls
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from pydantic import BaseModel

# Dollars per million tokens (input, output), from https://platform.claude.com/docs/en/about-claude/pricing
# on 2026-12-15. The agent doesn't use prompt caching.
PRICES = {"claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0)}


class Call(BaseModel):
    model: str  # the model that answered, which can be a fallback
    input_tokens: int
    output_tokens: int
    seconds: float
    retries: int = 0

    @property
    def cost(self) -> float | None:
        """In dollars; None for a model without a listed price."""
        price = PRICES.get(self.model)
        return price and (self.input_tokens * price[0] + self.output_tokens * price[1]) / 1e6


_calls: ContextVar[list[Call] | None] = ContextVar("calls", default=None)


@contextmanager
def collect() -> Iterator[list[Call]]:
    calls: list[Call] = []
    token = _calls.set(calls)
    try:
        yield calls
    finally:
        _calls.reset(token)
        for call in calls:
            note(call)  # an outer collect() counts them too


def note(call: Call) -> None:
    calls = _calls.get()
    if calls is not None:
        calls.append(call)


def total_cost(calls: list[Call]) -> float | None:
    costs = [c.cost for c in calls]
    return None if None in costs else round(sum(costs), 5)
