"""State passed between the graph's nodes. Each node fills in the next field."""

from typing import TypedDict

from src.schemas import Case, CriterionResult, Decision, PolicyChunk, PriorAuthRequest


class AgentState(TypedDict, total=False):
    request: PriorAuthRequest  # input
    case: Case  # extract_facts
    chunks: list[PolicyChunk]  # retrieve_policy
    criteria: list[CriterionResult]  # check_criteria
    decision: Decision  # decide
