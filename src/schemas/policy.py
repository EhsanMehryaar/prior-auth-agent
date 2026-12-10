"""Schema for one policy chunk: a single NCD criterion plus its metadata."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

CriterionType = Literal["requirement", "exclusion", "documentation", "definition", "ced"]


class PolicyChunk(BaseModel):
    """One criterion from a Medicare NCD, chunked whole so its conditions stay together."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ncd_id: str = Field(pattern=r"^\d+\.\d+$", examples=["240.4"])
    service: str = Field(min_length=1, examples=["cpap"])
    section: str = Field(min_length=1, examples=["B. Nationally Covered Indications"])
    criterion_id: str = Field(pattern=r"^\d+\.\d+-[A-Z]+\d+$", examples=["240.4-C5"])
    criterion_type: CriterionType
    threshold: str | None = None
    source_url: HttpUrl
    effective_date: date
    text: str = Field(min_length=1)
