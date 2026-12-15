"""What an LLM step does when it goes wrong, and when it gives up.

- Claude is slow, busy or unreachable: the SDK waits and retries (limits in llm.py).
- The answer is malformed or breaks a rule: send it back with the error, up to MAX_REPAIRS times.
- The case has used MAX_CALLS calls: stop.

Giving up raises StepFailed. The graph turns that into a pause for a person, never into a decision.
"""

from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from src.agent.llm import BadAnswer, Repair, StepFailed, StructuredLLM, describe

T = TypeVar("T", bound=BaseModel)

MAX_REPAIRS = 2  # per step
MAX_CALLS = 14  # per case; the longest run without repairs makes 8

REPAIR_PROMPT = Path(__file__).parent / "prompts" / "repair.md"


class Asker:
    """Asks the LLM on behalf of one step, and counts what that took."""

    def __init__(self, llm: StructuredLLM, calls_left: int):
        self.llm = llm
        self.calls_left = calls_left
        self.calls = 0
        self.repairs: list[str] = []  # the problem behind each repair

    def __call__(self, system: str, user: str, schema: type[T], check: Callable[[T], object] = lambda answer: None) -> T:
        """Get an answer that fits the schema and passes check, which raises ValueError on a bad one."""
        repair = None
        while True:
            if self.calls >= self.calls_left:
                raise StepFailed(f"This case reached its limit of {MAX_CALLS} calls to Claude.")
            self.calls += 1
            try:
                answer = self.llm.complete(system, user, schema, repair)
                try:
                    check(answer)
                except ValueError as e:
                    raise BadAnswer(describe(e), answer.model_dump_json()) from e
                return answer
            except BadAnswer as e:
                if len(self.repairs) >= MAX_REPAIRS:
                    raise StepFailed(f"Claude's answer was still unusable after {MAX_REPAIRS} repairs: {e}") from e
                self.repairs.append(str(e))
                # A cut-off or empty answer has nothing to fix, so ask again from the start.
                repair = Repair(e.answer, REPAIR_PROMPT.read_text().replace("{problem}", str(e))) if e.answer else None
