"""What the reviewer screen needs to know, kept apart from how main.py draws it."""

import json
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from langgraph.types import Command

from src.agent.checkpoint import open_checkpoints
from src.agent.graph import build_graph, thread
from src.agent.llm import ENV_FILE, StructuredLLM
from src.schemas import CriterionResult, Decision, HumanReview, PriorAuthRequest
from src.schemas.decision import ced_in_play, discretionary_in_play, excused_routes, hard_failures

SAVED_RUN = Path(__file__).resolve().parents[1] / "evals" / "reports" / "week5_critic.json"


@dataclass(frozen=True)
class SavedResult:
    decision: Decision | None
    gold: str
    error: str | None
    scored: bool  # False for runs from before the judge, whose confidence is a placeholder


def load_saved_run(path: Path = SAVED_RUN) -> dict[str, SavedResult]:
    """The last recorded run over every case, by case id."""
    if not path.exists():
        return {}
    return {
        r["case_id"]: SavedResult(
            decision=Decision.model_validate(r["decision"]) if r["decision"] else None,
            gold=r["gold"],
            error=r["error"],
            scored="judgement" in r,
        )
        for r in json.loads(path.read_text())["results"]
    }


def live_runs_available() -> bool:
    load_dotenv(ENV_FILE)
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def drivers(decision: Decision) -> list[CriterionResult]:
    """The criteria that led to a deny or a human review, matching the rules in src/agent/decide.py."""
    criteria = decision.criteria
    if decision.outcome == "deny":
        return hard_failures(criteria)
    if decision.outcome == "approve":
        return []
    if ced_in_play(criteria):
        return [c for c in criteria if c.criterion_type == "ced"]
    if discretionary_in_play(criteria):
        return [c for c in criteria if c.criterion_type == "discretionary" and c.status != "not_applicable"]
    return [c for c in criteria if c.status == "missing_evidence"]


def in_display_order(decision: Decision) -> list[CriterionResult]:
    """Criteria that drove the outcome first, then the rest, with not-applicable ones last."""
    driving = {c.criterion_id for c in drivers(decision)}
    return sorted(
        decision.criteria, key=lambda c: (c.criterion_id not in driving, c.status == "not_applicable")
    )


def excused(decision: Decision) -> set[str]:
    return excused_routes(decision.criteria)


def load_run(case_id: str) -> dict:
    """The case's live run from the checkpoint file: finished, paused, or empty if there is none."""
    with open_checkpoints() as saver:
        return build_graph(None, saver).get_state(thread(case_id)).values


def stream_run(llm: StructuredLLM, request: PriorAuthRequest) -> Iterator[str]:
    """Run a case from the start, yielding each step as it finishes. Replaces the case's earlier run."""
    with open_checkpoints() as saver:
        saver.delete_thread(request.case_id)
        for update in build_graph(llm, saver).stream(
            {"request": request}, thread(request.case_id), stream_mode="updates"
        ):
            yield from update


def is_paused(run: dict) -> bool:
    return "decision" in run and "final" not in run


def answer(case_id: str, review: HumanReview) -> None:
    """Resume a paused case with the reviewer's decision. Needs no LLM."""
    with open_checkpoints() as saver:
        build_graph(None, saver).invoke(Command(resume=review.model_dump()), thread(case_id))
