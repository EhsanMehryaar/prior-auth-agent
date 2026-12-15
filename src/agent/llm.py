"""The one place the agent talks to an LLM, so the provider can change without touching the graph."""

import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TypeVar

import anthropic
from anthropic.types.beta import BetaMessage
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from src.agent import usage

T = TypeVar("T", bound=BaseModel)

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
MODEL = "claude-sonnet-5-5"
EFFORT = "high"
MAX_TOKENS = 16000

# The SDK retries timeouts, rate limits and server errors, waiting longer each time (0.5s, 1s, 2s, 4s)
# or as long as the server asks. These are the limits on that.
MAX_RETRIES = 4
TIMEOUT = 120.0  # seconds per try
MAX_WAIT = 60.0  # if the server asks for a longer wait than this, stop retrying


class StepFailed(Exception):
    """A step gave up for good. The message is shown to the reviewer."""


class Declined(StepFailed):
    """Claude refused to answer, which says something about the agent, unlike an outage."""


class BadAnswer(Exception):
    """Claude answered, but the answer can't be used. Holds the raw answer so it can be sent back."""

    def __init__(self, problem: str, answer: str = ""):
        super().__init__(problem)
        self.answer = answer


@dataclass(frozen=True)
class Repair:
    """A rejected answer and the message that asks for a better one."""

    answer: str
    message: str


class StructuredLLM(Protocol):
    def complete(self, system: str, user: str, schema: type[T], repair: Repair | None = None) -> T:
        """Answer the prompt with a validated instance of schema.

        Raises BadAnswer if the answer can't be used, and StepFailed if there is no point in asking again.
        """
        ...


class ClaudeLLM:
    """Claude with structured output. Counts tokens and which models answered, across threads."""

    def __init__(self, client: anthropic.Anthropic, model: str = MODEL):
        self.client = client
        self.model = model
        self.input_tokens = 0
        self.output_tokens = 0
        self.retries = 0
        self.models: dict[str, int] = {}
        self._lock = threading.Lock()

    def complete(self, system: str, user: str, schema: type[T], repair: Repair | None = None) -> T:
        messages = [{"role": "user", "content": user}]
        if repair:
            messages += [{"role": "assistant", "content": repair.answer}, {"role": "user", "content": repair.message}]
        started = time.monotonic()
        try:
            # create, not parse: parse raises on a malformed answer and loses its text and token counts.
            raw = self.client.beta.messages.with_raw_response.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=messages,
                output_config={
                    "effort": EFFORT,
                    "format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)},
                },
                # If a safety classifier wrongly declines a medical case, another Claude model answers.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            response = raw.parse()
        except anthropic.APITimeoutError as e:
            raise StepFailed("Claude did not answer in time, even after retries.") from e
        except anthropic.APIConnectionError as e:
            raise StepFailed("Claude could not be reached, even after retries.") from e
        except anthropic.RateLimitError as e:
            raise StepFailed("Claude kept refusing calls because of the rate limit (429).") from e
        except anthropic.APIStatusError as e:
            if e.status_code < 500 and e.status_code not in (408, 409):
                raise  # a setup problem, such as a bad key or no credit: not something a reviewer can settle
            raise StepFailed(f"Claude's service kept failing, even after retries ({e.status_code}).") from e
        if not isinstance(response, BetaMessage) or not response.usage:
            raise BadAnswer("the reply did not come from Claude")  # such as a proxy's error page
        usage.note(
            usage.Call(
                model=response.model,
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
                seconds=round(time.monotonic() - started, 2),
                retries=raw.retries_taken,
            )
        )
        with self._lock:
            self.retries += raw.retries_taken
            self.input_tokens += response.usage.input_tokens
            self.output_tokens += response.usage.output_tokens
            self.models[response.model] = self.models.get(response.model, 0) + 1
        if response.stop_reason == "refusal":
            raise Declined("Claude declined to answer this step.")
        if response.stop_reason != "end_turn":
            raise BadAnswer(f"the answer was cut off (stop_reason: {response.stop_reason})")
        answer = next((b.text for b in reversed(response.content) if b.type == "text"), "")
        if not answer:
            raise BadAnswer("the answer was empty")
        try:
            return schema.model_validate_json(answer)
        except ValidationError as e:
            raise BadAnswer(describe(e), answer) from e


def describe(error: ValueError) -> str:
    """The error in one line, without Pydantic's links."""
    if isinstance(error, ValidationError):
        return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'answer'}: {e['msg']}" for e in error.errors())
    return str(error)


def _cap_wait(response) -> None:
    """Don't retry when the server asks for a long wait. The SDK would sleep for however long it says."""
    try:
        wait = float(response.headers.get("retry-after", 0))
    except ValueError:
        return  # a date; the API sends seconds
    if wait > MAX_WAIT:
        response.headers["x-should-retry"] = "false"


def make_client(**http_options) -> anthropic.Anthropic:
    """The Anthropic client with our limits. Tests pass a fake transport."""
    http = anthropic.DefaultHttpxClient(event_hooks={"response": [_cap_wait]}, **http_options)
    return anthropic.Anthropic(max_retries=MAX_RETRIES, timeout=TIMEOUT, http_client=http)


def get_llm(model: str = MODEL) -> ClaudeLLM:
    load_dotenv(ENV_FILE)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and fill it in.")
    return ClaudeLLM(make_client(), model)
