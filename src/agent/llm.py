"""The one place the agent talks to an LLM, so the provider can change without touching the graph."""

import os
import threading
from pathlib import Path
from typing import Protocol, TypeVar

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
MODEL = "claude-opus-5-5"
EFFORT = "high"
MAX_TOKENS = 16000


class StructuredLLM(Protocol):
    def complete(self, system: str, user: str, schema: type[T]) -> T:
        """Answer the prompt with a validated instance of schema."""
        ...


class ClaudeLLM:
    """Claude with structured output. Counts tokens and which models answered, across threads."""

    def __init__(self, client: anthropic.Anthropic, model: str = MODEL):
        self.client = client
        self.model = model
        self.input_tokens = 0
        self.output_tokens = 0
        self.models: dict[str, int] = {}
        self._lock = threading.Lock()

    def complete(self, system: str, user: str, schema: type[T]) -> T:
        response = self.client.beta.messages.parse(
            model=self.model,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": EFFORT},
            output_format=schema,
            # If a safety classifier wrongly declines a medical case, another Claude model answers.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        with self._lock:
            self.input_tokens += response.usage.input_tokens
            self.output_tokens += response.usage.output_tokens
            self.models[response.model] = self.models.get(response.model, 0) + 1
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise RuntimeError(f"Claude returned no usable answer (stop_reason: {response.stop_reason})")
        return response.parsed_output


def get_llm(model: str = MODEL) -> ClaudeLLM:
    load_dotenv(ENV_FILE)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and fill it in.")
    return ClaudeLLM(anthropic.Anthropic(), model)
