"""Schema for one policy chunk: a single NCD criterion plus its metadata."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_serializer

# requirement: the patient must meet it.  exclusion: rules coverage out.
# documentation: what the record must show.  definition: how terms and readings are defined.
# ced: coverage with evidence development (only inside a qualifying study).
# discretionary: the MAC may choose to cover; the agent routes these cases to human review.
CriterionType = Literal["requirement", "exclusion", "documentation", "definition", "ced", "discretionary"]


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

    @field_serializer("source_url")
    def _url_as_text(self, url: HttpUrl) -> str:
        return str(url)  # checkpoints can't store a URL object

    @property
    def search_text(self) -> str:
        """What every search sees: the section and threshold too, so their keywords count."""
        return "\n".join(filter(None, (self.section, self.threshold, self.text)))
