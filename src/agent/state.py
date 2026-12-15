"""State passed between the graph's nodes."""

from typing import TypedDict

from src.schemas import (
    Case,
    CriterionResult,
    CriticReview,
    Decision,
    FinalDecision,
    Judgement,
    PolicyChunk,
    PriorAuthRequest,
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
    final: FinalDecision  # finalize or human_review
