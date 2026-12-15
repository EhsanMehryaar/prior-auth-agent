"""Schemas for the checks after the criteria: the critic, the judge and the human reviewer."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# The agent or a person can close a case only with one of these.
FinalOutcome = Literal["approve", "deny"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CriticIssue(_Strict):
    criterion_id: str
    # quote_not_found comes from code, not from the LLM.
    problem: Literal["unsupported_claim", "wrong_threshold", "missed_evidence", "wrong_status", "quote_not_found"]
    explanation: str


class CriticReview(_Strict):
    """What the critic objects to. An empty list means it accepts every finding."""

    issues: list[CriticIssue]


class Judgement(_Strict):
    confidence: float = Field(ge=0.0, le=1.0, description="Probability that the outcome is right, from 0 to 1.")
    reason: str


class StepFailure(_Strict):
    """A step that gave up for a technical reason, so the agent made no decision."""

    step: str
    reason: str


class HumanReview(_Strict):
    """A reviewer's answer to a paused case."""

    outcome: FinalOutcome
    note: str = Field(min_length=1, description="Why the reviewer decided this way.")


class FinalDecision(_Strict):
    """How the case was closed, and by whom. The agent's own Decision is kept next to it."""

    case_id: str
    outcome: FinalOutcome
    decided_by: Literal["agent", "human"]
    note: str
