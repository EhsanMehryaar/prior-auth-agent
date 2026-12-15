"""Citation correctness: does each quote exist, and does it support the claim?

The first question is answered in code. The second is graded by an LLM, by default a different Claude model
from the agent's. The grades are an LLM's opinion: spot-check them before quoting the number.
"""

import json

from pydantic import BaseModel, ConfigDict

from src.agent.graph import load_prompt
from src.agent.llm import StructuredLLM
from src.agent.quotes import quote_in_policy, quote_in_record
from src.agent.reliability import Asker
from src.agent.run import load_request
from src.retrieval.ingest import load_chunks

GRADER_MODEL = "claude-opus-5-5"


class CitationGrade(BaseModel):
    model_config = ConfigDict(extra="forbid")

    criterion_id: str
    patient_quote_supports: bool
    policy_quote_supports: bool
    explanation: str


class CitationGrades(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grades: list[CitationGrade]


def cited(result: dict) -> list[dict]:
    """The findings that quote the patient's record."""
    return [c for c in (result["decision"] or {"criteria": []})["criteria"] if c["patient_quote"]]


def check_quotes(result: dict) -> list[dict]:
    """Are the quotes word for word in the notes and in the policy?"""
    request = load_request(result["case_id"])
    chunks = {c.criterion_id: c for c in load_chunks()}
    return [
        {
            "criterion_id": c["criterion_id"],
            "patient_quote_exact": quote_in_record(c["patient_quote"], request),
            "policy_quote_exact": quote_in_policy(c["policy_quote"], chunks[c["criterion_id"]]),
        }
        for c in cited(result)
    ]


def grade_citations(llm: StructuredLLM, result: dict) -> list[dict]:
    findings = cited(result)
    if not findings:
        return []
    request = load_request(result["case_id"])
    chunks = {c.criterion_id: c for c in load_chunks()}
    user = json.dumps(
        {
            "case_id": request.case_id,
            "notes": request.notes,
            "requested_service": request.requested_service.model_dump(mode="json"),
            "findings": [{**f, "criterion_text": chunks[f["criterion_id"]].text} for f in findings],
        },
        indent=2,
        ensure_ascii=False,
    )
    expected = sorted(f["criterion_id"] for f in findings)

    def one_each(answer: CitationGrades) -> None:
        if sorted(g.criterion_id for g in answer.grades) != expected:
            raise ValueError(f"return exactly one grade for each of: {', '.join(expected)}")

    answer = Asker(llm, calls_left=3)(load_prompt("grade_citations"), user, CitationGrades, check=one_each)
    return [g.model_dump() for g in answer.grades]
