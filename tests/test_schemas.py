"""Case and Decision schemas: the examples validate, quotes are verbatim, and the rules hold."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.retrieval.ingest import load_chunks, normalize
from src.schemas import Case, Decision

EXAMPLES = Path(__file__).resolve().parents[1] / "data" / "examples"
CASE_JSON = json.loads((EXAMPLES / "case_example.json").read_text())
DECISION_JSON = json.loads((EXAMPLES / "decision_example.json").read_text())


@pytest.fixture(scope="module")
def case():
    return Case.model_validate(CASE_JSON)


@pytest.fixture(scope="module")
def decision():
    return Decision.model_validate(DECISION_JSON)


def test_examples_validate(case, decision):
    assert decision.case_id == case.case_id


def test_example_quotes_are_verbatim(case, decision):
    chunks = {c.criterion_id: c for c in load_chunks()}
    notes = normalize(case.notes)
    for result in decision.criteria:
        chunk = chunks[result.criterion_id]
        assert chunk.service == case.requested_service.service
        assert chunk.criterion_type != "definition", "definitions are not scored on their own"
        assert normalize(result.policy_quote) in normalize(chunk.text), result.criterion_id
        if result.patient_quote:
            assert normalize(result.patient_quote) in notes, result.criterion_id


def _decision_with(**changes):
    return {**DECISION_JSON, **changes}


def _criteria_with(index, **changes):
    criteria = [dict(c) for c in DECISION_JSON["criteria"]]
    criteria[index].update(changes)
    return criteria


@pytest.mark.parametrize(
    "bad",
    [
        _decision_with(criteria=_criteria_with(1, status="missing_evidence")),  # approve with a gap
        _decision_with(outcome="deny"),  # deny with nothing not met
        _decision_with(criteria=_criteria_with(0, patient_quote=None)),  # met without evidence
        _decision_with(criteria=DECISION_JSON["criteria"] + DECISION_JSON["criteria"][:1]),  # duplicate
        _decision_with(confidence=1.5),
        _decision_with(outcome="maybe"),
        _decision_with(criteria=[]),
    ],
)
def test_decision_rules(bad):
    with pytest.raises(ValidationError):
        Decision.model_validate(bad)


def test_missing_evidence_can_go_to_human_review():
    review = _decision_with(outcome="needs_human_review", criteria=_criteria_with(1, status="missing_evidence", patient_quote=None))
    assert Decision.model_validate(review).outcome == "needs_human_review"


def test_deny_with_a_failed_criterion_is_valid():
    deny = _decision_with(outcome="deny", criteria=_criteria_with(4, status="not_met"))
    assert Decision.model_validate(deny).outcome == "deny"


@pytest.mark.parametrize(
    "bad",
    [
        {**CASE_JSON, "synthetic": False},
        {**CASE_JSON, "diagnoses": [{"icd10": "sleep apnea", "description": "x"}]},
        {**CASE_JSON, "diagnoses": []},
        {**CASE_JSON, "demographics": {"age": 150, "sex": "female"}},
        {**CASE_JSON, "requested_service": {**CASE_JSON["requested_service"], "service": "wheelchair"}},
        {**CASE_JSON, "prior_treatments": [{"name": "x", "start_date": "2026-02-01", "end_date": "2026-01-01"}]},
        {**CASE_JSON, "ssn": "000-00-0000"},
    ],
)
def test_case_rules(bad):
    with pytest.raises(ValidationError):
        Case.model_validate(bad)
