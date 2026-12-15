"""State passed between the graph's nodes."""

from operator import add
from typing import Annotated, TypedDict

from src.schemas import (
    Case,
    CriterionResult,
    CriticReview,
    Decision,
    FinalDecision,
    Judgement,
    PolicyChunk,
    PriorAuthRequest,
    StepFailure,
)


class AgentState(TypedDict, total=False):
    request: PriorAuthRequest  # input
    case: Case  # extract_facts
    chunks: list[PolicyChunk]  # retrieve_policy
    criteria: list[CriterionResult]  # check_criteria, then revise_criteria
    first_criteria: list[CriterionResult]  # check_criteria; kept to measure what the critic changed
    reviews: list[CriticReview]  # critic, one per pass
    judgement: Judgement  # judge
    decision: Decision  # judge; the agent's own decision, before any human review
    calls: Annotated[int, add]  # answers asked of the LLM so far, repairs included
    repairs: Annotated[list[str], add]  # each answer that was sent back, and why
    failure: StepFailure  # the step that gave up; the case then goes to a person without a decision
    final: FinalDecision  # finalize or human_review
