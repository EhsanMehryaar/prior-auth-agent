"""Check that quotes are word for word, without an LLM.

A quote may skip text with "...": then each part has to be in the source.
"""

import re

from src.schemas import CriterionResult, CriticIssue, PolicyChunk, PriorAuthRequest


def _squash(text: str) -> str:
    return " ".join(text.split())


def _found(quote: str, sources: tuple[str, ...]) -> bool:
    parts = [p for p in (_squash(part) for part in re.split(r"\.{3}|…", quote)) if p]
    return bool(parts) and all(any(part in _squash(source) for source in sources) for part in parts)


def quote_in_record(quote: str, request: PriorAuthRequest) -> bool:
    """Is the quote in the notes or the request form?"""
    service = request.requested_service
    return _found(quote, (request.notes, service.item, service.ordering_practitioner or ""))


def quote_in_policy(quote: str, chunk: PolicyChunk) -> bool:
    return _found(quote, (chunk.text,))


def quote_issues(
    criteria: list[CriterionResult], request: PriorAuthRequest, chunks: list[PolicyChunk]
) -> list[CriticIssue]:
    by_id = {c.criterion_id: c for c in chunks}
    issues = []
    for c in criteria:
        wrong = []
        if c.patient_quote and not quote_in_record(c.patient_quote, request):
            wrong.append("patient_quote is not word for word in the request or notes")
        if not quote_in_policy(c.policy_quote, by_id[c.criterion_id]):
            wrong.append("policy_quote is not word for word in the criterion")
        if wrong:
            issues.append(
                CriticIssue(criterion_id=c.criterion_id, problem="quote_not_found", explanation="; ".join(wrong) + ".")
            )
    return issues
