"""What the reviewer screen needs to know, kept apart from how main.py draws it."""

import json
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from langgraph.types import Command

from src.agent import tracing
from src.agent.checkpoint import open_checkpoints
from src.agent.graph import build_graph, thread
from src.agent.llm import ENV_FILE, StructuredLLM
from src.schemas import CriterionResult, CriticReview, Decision, HumanReview, Judgement, PriorAuthRequest
from src.schemas.decision import ced_in_play, discretionary_in_play, excused_routes, hard_failures

SAVED_RUN = Path(__file__).resolve().parents[1] / "evals" / "reports" / "gold.json"


@dataclass(frozen=True)
class SavedResult:
    decision: Decision | None
    gold: str
    error: str | None
    reviews: list[CriticReview]
    judgement: Judgement | None  # None for runs from before the judge, whose confidence is a placeholder
    before_critic: str | None  # the outcome the first findings would have led to
    pause_reasons: list[str]


def load_saved_run(path: Path = SAVED_RUN) -> dict[str, SavedResult]:
    """The last recorded run over every case, by case id."""
    if not path.exists():
        return {}
    return {
        r["case_id"]: SavedResult(
            decision=Decision.model_validate(r["decision"]) if r["decision"] else None,
            gold=r["gold"],
            error=r["error"],
            reviews=[CriticReview.model_validate(review) for review in r.get("reviews") or []],
            judgement=Judgement.model_validate(r["judgement"]) if r.get("judgement") else None,
            before_critic=r.get("outcome_before_critic"),
            pause_reasons=r.get("pause_reasons") or [],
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


def stream_run(llm: StructuredLLM, request: PriorAuthRequest, resume: bool = False) -> Iterator[str]:
    """Run a case, yielding each step as it finishes.

    Starts over and replaces the case's earlier run, unless resume is set: then an
    interrupted run continues after its last finished step.
    """
    tracing.turn_on()
    trace = tracing.observe("prior-auth case", "agent", metadata={"case_id": request.case_id})
    with trace, open_checkpoints() as saver:
        if not resume:
            saver.delete_thread(request.case_id)
        for update in build_graph(llm, saver).stream(
            None if resume else {"request": request},
            thread(request.case_id),
            stream_mode="updates",
            durability="sync",  # save each step before the next one; the default can lose them all if killed
        ):
            yield from update


def is_paused(run: dict) -> bool:
    return ("decision" in run or "failure" in run) and "final" not in run


def is_interrupted(run: dict) -> bool:
    """The run started but died before it reached a decision or a pause."""
    return bool(run) and not {"decision", "failure", "final"} & set(run)


def answer(case_id: str, review: HumanReview) -> None:
    """Resume a paused case with the reviewer's decision. Needs no LLM."""
    with open_checkpoints() as saver:
        build_graph(None, saver).invoke(Command(resume=review.model_dump()), thread(case_id))
