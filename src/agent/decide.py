"""Turn criterion results into a decision with plain rules, no LLM.

The rules are the routing rules in prior_auth_agent_plan.md, checked in this order:

1. CED in play (met or unclear): human review, even if other criteria fail, because
   CED exists for patients who don't qualify under the regular criteria.
2. A hard criterion fails: deny. Failures that 240.2-D1 covers don't count, and
   100.1-D4 is a hard criterion, so failing it denies a discretionary procedure.
   240.2-C5 to C8 are alternative routes: a failed one counts only if no other
   route is met or missing evidence.
3. Anything discretionary, missing or otherwise unresolved: human review.
4. Everything met or not applicable, with at least one requirement met: approve.
"""

from src.schemas import CriterionResult, Decision, Outcome
from src.schemas.decision import ced_in_play, discretionary_in_play, excused_routes, hard_failures

# Placeholder: real confidence scores come with the judge in Week 5.
PLACEHOLDER_CONFIDENCE = 0.5


def _list(criteria: list[CriterionResult]) -> str:
    return "; ".join(f"{c.criterion_id} ({c.reasoning.rstrip('.')})" for c in criteria)


def route(criteria: list[CriterionResult]) -> tuple[Outcome, str]:
    """Return the outcome and a one-line rationale naming the criteria that drove it."""
    if ced_in_play(criteria):
        return "needs_human_review", "CED coverage can't be verified by the agent: " + _list(
            [c for c in criteria if c.criterion_type == "ced"]
        )

    failures = hard_failures(criteria)
    if failures:
        return "deny", "Not met: " + _list(failures)

    if discretionary_in_play(criteria):
        return "needs_human_review", "The MAC decides: " + _list(
            [c for c in criteria if c.criterion_type == "discretionary" and c.status != "not_applicable"]
        )

    gaps = [c for c in criteria if c.status == "missing_evidence"]
    if gaps:
        return "needs_human_review", "Missing evidence: " + _list(gaps)

    excused = excused_routes(criteria)
    unresolved = [c for c in criteria if c.status == "not_met" and c.criterion_id not in excused]
    if unresolved:
        return "needs_human_review", "Not met, but not grounds for a deny: " + _list(unresolved)

    met = [c for c in criteria if c.criterion_type == "requirement" and c.status == "met"]
    if not met:
        return "needs_human_review", "No coverage requirement was shown to be met."
    return "approve", "All applicable criteria are met: " + ", ".join(c.criterion_id for c in met)


def make_decision(case_id: str, criteria: list[CriterionResult]) -> Decision:
    outcome, rationale = route(criteria)
    return Decision(
        case_id=case_id,
        outcome=outcome,
        criteria=criteria,
        confidence=PLACEHOLDER_CONFIDENCE,
        rationale=rationale,
    )
