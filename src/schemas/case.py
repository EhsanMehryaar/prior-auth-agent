"""Schema for a synthetic prior-authorization request (a "case")."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Service = Literal["cpap", "home_oxygen", "bariatric_surgery"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Demographics(_Strict):
    age: int = Field(ge=0, le=120)
    sex: Literal["female", "male", "other", "unknown"]


class Diagnosis(_Strict):
    icd10: str = Field(pattern=r"^[A-Z][0-9][0-9A-Z](\.[0-9A-Z]{1,4})?$", examples=["G47.33"])
    description: str = Field(min_length=1)


class Measurement(_Strict):
    """One measurement, e.g. AHI from a sleep study or SpO2 at rest."""

    name: str = Field(min_length=1, examples=["AHI", "RDI", "SpO2", "PaO2", "BMI", "hematocrit"])
    value: float
    unit: str = Field(examples=["events/h", "%", "mm Hg", "kg/m2"])
    date: date
    method: str | None = Field(default=None, examples=["attended PSG", "HST Type III", "arterial blood gas"])
    context: str | None = Field(default=None, examples=["at rest, room air", "during sleep", "during exercise"])


class PriorTreatment(_Strict):
    name: str = Field(min_length=1)
    start_date: date | None = None
    end_date: date | None = None
    outcome: str | None = None

    @model_validator(mode="after")
    def _dates_in_order(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date is before start_date")
        return self


class RequestedService(_Strict):
    service: Service
    item: str = Field(min_length=1, examples=["CPAP device", "laparoscopic Roux-en-Y gastric bypass"])
    ordering_practitioner: str | None = None
    request_date: date


class Case(_Strict):
    """A synthetic prior-authorization request. Never real patient data."""

    case_id: str = Field(pattern=r"^[a-z_]+-\d{3}$", examples=["cpap-001"])
    synthetic: Literal[True] = True
    demographics: Demographics
    diagnoses: list[Diagnosis] = Field(min_length=1)
    test_results: list[Measurement] = []
    prior_treatments: list[PriorTreatment] = []
    requested_service: RequestedService
    notes: str = Field(description="Clinical notes; patient-record quotes in a Decision come from here.")


class PriorAuthRequest(_Strict):
    """What the agent receives: the request form and the free-text notes, before any facts are extracted."""

    case_id: str = Field(pattern=r"^[a-z_]+-\d{3}$", examples=["cpap-001"])
    synthetic: Literal[True] = True
    requested_service: RequestedService
    notes: str = Field(min_length=1)


class ExtractedFacts(_Strict):
    """What the LLM pulls out of the notes. Together with the request it makes a Case."""

    demographics: Demographics
    diagnoses: list[Diagnosis] = Field(min_length=1)
    test_results: list[Measurement]
    prior_treatments: list[PriorTreatment]
