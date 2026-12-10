"""Schemas for the agent's output: one result per criterion, and the final decision."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CriterionStatus = Literal["met", "not_met", "missing_evidence", "not_applicable"]
Outcome = Literal["approve", "deny", "needs_human_review"]


class CriterionResult(BaseModel):
    """How the case fares against one policy criterion.

    met: the criterion does not stand in the way of coverage. For an exclusion,
         met means the exclusion does not apply.
    not_met: the record shows the criterion fails (or the exclusion applies).
    missing_evidence: the record does not say either way.
    not_applicable: the criterion does not apply to this case (e.g. CED for a
         patient who is not in a study).
    """

    model_config = ConfigDict(extra="forbid")

    criterion_id: str = Field(pattern=r"^\d+\.\d+-[A-Z]+\d+$")
    status: CriterionStatus
    patient_quote: str | None = Field(default=None, description="Verbatim text from the case notes.")
    policy_quote: str = Field(min_length=1, description="Verbatim text from the policy chunk.")
    reasoning: str = Field(min_length=1)

    @model_validator(mode="after")
    def _quote_needed_for_a_finding(self):
        if self.status in ("met", "not_met") and not self.patient_quote:
            raise ValueError(f"{self.criterion_id}: status {self.status!r} needs a patient_quote")
        return self


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(pattern=r"^[a-z_]+-\d{3}$")
    outcome: Outcome
    criteria: list[CriterionResult] = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def _outcome_matches_criteria(self):
        ids = [c.criterion_id for c in self.criteria]
        if len(ids) != len(set(ids)):
            raise ValueError("each criterion may appear only once")
        statuses = {c.status for c in self.criteria}
        if self.outcome == "approve" and statuses & {"not_met", "missing_evidence"}:
            raise ValueError("approve needs every criterion met or not applicable")
        if self.outcome == "deny" and "not_met" not in statuses:
            raise ValueError("deny needs at least one criterion not met; missing evidence goes to human review")
        return self
