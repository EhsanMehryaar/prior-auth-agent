"""Schemas for the agent's output: one result per criterion, and the final decision.

The outcome rules depend on each criterion's type (see the routing rules in
prior_auth_agent_plan.md):

- Only hard criteria (requirement, exclusion, documentation) can justify a deny.
- A discretionary criterion in play (anything but not_applicable) means the MAC
  decides, so the outcome is needs_human_review unless a hard criterion fails.
- CED never justifies a deny; if it is met or unclear, a human reviews the case.
- Definitions explain terms and are never scored on their own.
- Some discretionary criteria exist for patients who fail specific hard
  criteria (DISCRETION_OVERRIDES). When one is in play, those failures are the
  MAC's call and can't justify a deny on their own.
- Some hard criteria are alternative ways to qualify (ALTERNATIVE_ROUTES). A
  failed route doesn't count while another one is met or missing evidence.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, model_validator

from src.schemas.policy import CriterionType, PolicyChunk

CriterionStatus = Literal["met", "not_met", "missing_evidence", "not_applicable"]
Outcome = Literal["approve", "deny", "needs_human_review"]

HARD_TYPES: frozenset[str] = frozenset({"requirement", "exclusion", "documentation"})

# Discretionary criteria that cover patients who fail certain hard criteria.
# 240.2-D1: the MAC may cover patients "not described in subsection B", i.e. who
# fail the hypoxemia criteria. Exclusions (subsection C) still deny.
DISCRETION_OVERRIDES: dict[str, frozenset[str]] = {
    "240.2-D1": frozenset({"240.2-C1", "240.2-C5", "240.2-C6", "240.2-C7", "240.2-C8"}),
}

# Criteria that are alternative ways to qualify: meeting any one is enough.
# 240.2-C5 to C8: Group I at rest, during sleep, during exercise, and Group II.
ALTERNATIVE_ROUTES: tuple[frozenset[str], ...] = (frozenset({"240.2-C5", "240.2-C6", "240.2-C7", "240.2-C8"}),)


class CriterionResult(BaseModel):
    """How the case fares against one policy criterion.

    met: the criterion does not stand in the way of coverage. For an exclusion,
         met means the exclusion does not apply.
    not_met: the record shows the criterion fails (or the exclusion applies).
    missing_evidence: the record does not say either way.
    not_applicable: the criterion does not apply to this case (e.g. CED for a
         patient who is not in a study).

    criterion_type is copied from the policy chunk, never chosen by the LLM.
    Pass context={"chunks": {...}} when validating to check it against the policy.
    """

    model_config = ConfigDict(extra="forbid")

    criterion_id: str = Field(pattern=r"^\d+\.\d+-[A-Z]+\d+$")
    criterion_type: CriterionType
    status: CriterionStatus
    patient_quote: str | None = Field(default=None, description="Verbatim text from the case notes.")
    policy_quote: str = Field(min_length=1, description="Verbatim text from the policy chunk.")
    reasoning: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self, info: ValidationInfo):
        if self.criterion_type == "definition":
            raise ValueError(f"{self.criterion_id}: definitions are not scored on their own")
        if self.status in ("met", "not_met") and not self.patient_quote:
            raise ValueError(f"{self.criterion_id}: status {self.status!r} needs a patient_quote")
        chunks: dict[str, PolicyChunk] | None = (info.context or {}).get("chunks")
        if chunks is not None:
            chunk = chunks.get(self.criterion_id)
            if chunk is None:
                raise ValueError(f"{self.criterion_id}: not a known policy criterion")
            if chunk.criterion_type != self.criterion_type:
                raise ValueError(
                    f"{self.criterion_id}: criterion_type {self.criterion_type!r} does not match the policy ({chunk.criterion_type!r})"
                )
        return self


class CriterionFinding(BaseModel):
    """The LLM's finding on one criterion. Code adds criterion_type from the policy to make a CriterionResult."""

    model_config = ConfigDict(extra="forbid")

    criterion_id: str
    status: CriterionStatus
    patient_quote: str | None = Field(description="Verbatim text from the case notes; null if there is none.")
    policy_quote: str = Field(description="Verbatim text from the policy criterion.")
    reasoning: str


class CriteriaFindings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    findings: list[CriterionFinding]


def discretionary_in_play(criteria: list[CriterionResult]) -> bool:
    return any(c.criterion_type == "discretionary" and c.status != "not_applicable" for c in criteria)


def ced_in_play(criteria: list[CriterionResult]) -> bool:
    return any(c.criterion_type == "ced" and c.status in ("met", "missing_evidence") for c in criteria)


def excused_routes(criteria: list[CriterionResult]) -> set[str]:
    """Failed routes that don't count, because another route is met or may still be met."""
    status = {c.criterion_id: c.status for c in criteria}
    excused: set[str] = set()
    for routes in ALTERNATIVE_ROUTES:
        if any(status.get(r) in ("met", "missing_evidence") for r in routes):
            excused |= {r for r in routes if status.get(r) == "not_met"}
    return excused


def hard_failures(criteria: list[CriterionResult]) -> list[CriterionResult]:
    """Hard criteria that are not met, leaving out excused routes and those a discretionary criterion covers."""
    overridden = excused_routes(criteria)
    for c in criteria:
        if c.criterion_type == "discretionary" and c.status != "not_applicable":
            overridden |= DISCRETION_OVERRIDES.get(c.criterion_id, frozenset())
    return [
        c
        for c in criteria
        if c.criterion_type in HARD_TYPES and c.status == "not_met" and c.criterion_id not in overridden
    ]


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

        hard_fail = bool(hard_failures(self.criteria))
        gaps = any(c.status == "missing_evidence" for c in self.criteria)
        excused = excused_routes(self.criteria)
        any_not_met = any(c.status == "not_met" and c.criterion_id not in excused for c in self.criteria)
        discretionary = discretionary_in_play(self.criteria)
        ced = ced_in_play(self.criteria)

        if self.outcome == "deny" and not hard_fail:
            raise ValueError(
                "deny needs a requirement, exclusion or documentation criterion not met "
                "(and not one a discretionary criterion in play covers); "
                "discretionary, CED and missing evidence go to human review"
            )
        if self.outcome == "approve":
            if any_not_met or gaps:
                raise ValueError("approve needs every criterion met or not applicable (except routes another route makes up for)")
            if discretionary:
                raise ValueError("a discretionary criterion is in play: the MAC decides, so route to human review")
            if ced:
                raise ValueError("CED coverage can't be verified by the agent: route to human review")
        return self
