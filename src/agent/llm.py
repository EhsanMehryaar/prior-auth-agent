"""The one place the agent talks to an LLM, so the provider can change without touching the graph."""

from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class StructuredLLM(Protocol):
    def complete(self, system: str, user: str, schema: type[T]) -> T:
        """Answer the prompt with a validated instance of schema."""
        ...


def get_llm() -> StructuredLLM:
    raise NotImplementedError("No LLM provider has been chosen yet (Claude or OpenAI). Add its client here.")
