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


CHUNKS = {c.criterion_id: c for c in load_chunks()}


@pytest.fixture(scope="module")
def decision():
    return Decision.model_validate(DECISION_JSON, context={"chunks": CHUNKS})


def test_examples_validate(case, decision):
    assert decision.case_id == case.case_id


def test_example_quotes_are_verbatim(case, decision):
    chunks = CHUNKS
    notes = normalize(case.notes)
    for result in decision.criteria:
        chunk = chunks[result.criterion_id]
        assert chunk.service == case.requested_service.service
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


def _result(criterion_id, criterion_type, status, quote="synthetic quote"):
    return {
        "criterion_id": criterion_id,
        "criterion_type": criterion_type,
        "status": status,
        "patient_quote": quote if status in ("met", "not_met") else None,
        "policy_quote": "policy text",
        "reasoning": "test",
    }


def _decision(outcome, *results):
    return {"case_id": "bariatric_surgery-001", "outcome": outcome, "criteria": list(results), "confidence": 0.8, "rationale": "test"}


def test_type_must_match_the_policy():
    wrong = _decision_with(criteria=_criteria_with(3, criterion_type="requirement"))  # C4 is documentation
    with pytest.raises(ValidationError, match="does not match the policy"):
        Decision.model_validate(wrong, context={"chunks": CHUNKS})
    unknown = _decision_with(criteria=_criteria_with(0, criterion_id="240.4-C99"))
    with pytest.raises(ValidationError, match="not a known policy criterion"):
        Decision.model_validate(unknown, context={"chunks": CHUNKS})


@pytest.mark.parametrize(
    "outcome, results",
    [
        # Discretionary not met alone: the MAC decides, so no deny and no approve.
        ("deny", [_result("100.1-C3", "definition", "met")]),
        ("deny", [_result("100.1-D1", "discretionary", "not_met")]),
        ("approve", [_result("100.1-D1", "discretionary", "met"), _result("100.1-D4", "requirement", "met")]),
        # CED never justifies a deny, and a study case needs a human.
        ("deny", [_result("240.4-C8", "ced", "not_met")]),
        ("approve", [_result("240.4-C1", "requirement", "met"), _result("240.4-C8", "ced", "met")]),
        # Missing evidence alone is not grounds for a deny.
        ("deny", [_result("240.4-C5", "requirement", "missing_evidence")]),
        # 240.2-D1 covers patients who fail the hypoxemia criteria, so failing them can't justify a deny.
        ("deny", [_result("240.2-C1", "requirement", "not_met"), _result("240.2-D1", "discretionary", "met")]),
    ],
)
def test_type_aware_outcome_rules_reject(outcome, results):
    with pytest.raises(ValidationError):
        Decision.model_validate(_decision(outcome, *results))


@pytest.mark.parametrize(
    "outcome, results",
    [
        ("needs_human_review", [_result("100.1-D1", "discretionary", "not_met")]),
        ("needs_human_review", [_result("100.1-D1", "discretionary", "met"), _result("100.1-D4", "requirement", "met")]),
        # LSG with BMI under 35: the hard prerequisite fails, so the MAC can't cover it and deny is right.
        ("deny", [_result("100.1-D1", "discretionary", "met"), _result("100.1-D4", "requirement", "not_met")]),
        ("deny", [_result("240.2-X1", "exclusion", "not_met"), _result("240.2-D1", "discretionary", "missing_evidence")]),
        ("deny", [_result("240.4-C4", "documentation", "not_met")]),
        ("needs_human_review", [_result("240.4-C8", "ced", "missing_evidence")]),
        ("approve", [_result("240.2-C5", "requirement", "met"), _result("240.2-D2", "discretionary", "not_applicable")]),
        ("needs_human_review", [_result("240.2-C1", "requirement", "not_met"), _result("240.2-D1", "discretionary", "met")]),
        # D1 does not reach other hard criteria: without D1 in play, or with an exclusion, deny is still right.
        ("deny", [_result("240.2-C1", "requirement", "not_met"), _result("240.2-D1", "discretionary", "not_applicable")]),
        ("deny", [_result("240.2-C1", "requirement", "not_met"), _result("240.2-X2", "exclusion", "not_met"), _result("240.2-D1", "discretionary", "met")]),
        ("deny", [_result("240.2-C2", "documentation", "not_met"), _result("240.2-D1", "discretionary", "met")]),
    ],
)
def test_type_aware_outcome_rules_accept(outcome, results):
    assert Decision.model_validate(_decision(outcome, *results)).outcome == outcome
