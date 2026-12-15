"""Decision rules: the gold criteria give the gold outcomes, and each routing rule holds."""

from pathlib import Path

import pytest

from src.agent.decide import MIN_CONFIDENCE, make_decision, pause_reasons, route
from src.schemas import CriterionResult, CriticIssue, Decision

CASES = Path(__file__).resolve().parents[1] / "data" / "cases"
GOLD_IDS = sorted(p.name.removesuffix(".gold.json") for p in CASES.glob("*.gold.json"))


def _gold(case_id) -> Decision:
    return Decision.model_validate_json((CASES / f"{case_id}.gold.json").read_text())


def _result(criterion_id, criterion_type, status):
    return CriterionResult(
        criterion_id=criterion_id,
        criterion_type=criterion_type,
        status=status,
        patient_quote="quote" if status in ("met", "not_met") else None,
        policy_quote="policy",
        reasoning="test",
    )


MET = _result("240.2-C2", "requirement", "met")


@pytest.mark.parametrize("case_id", GOLD_IDS)
def test_rules_turn_gold_criteria_into_the_gold_outcome(case_id):
    gold = _gold(case_id)
    assert make_decision(case_id, gold.criteria, 0.9).outcome == gold.outcome


@pytest.mark.parametrize("criterion_type", ["requirement", "exclusion", "documentation"])
def test_any_hard_failure_denies(criterion_type):
    assert route([MET, _result("240.4-C4", criterion_type, "not_met")])[0] == "deny"


def test_missing_evidence_never_denies():
    assert route([MET, _result("240.4-C4", "documentation", "missing_evidence")])[0] == "needs_human_review"


def test_a_hard_failure_still_denies_when_other_evidence_is_missing():
    criteria = [_result("240.4-C5", "requirement", "not_met"), _result("240.4-C4", "documentation", "missing_evidence")]
    assert route(criteria)[0] == "deny"


@pytest.mark.parametrize("failed", ["240.2-C1", "240.2-C5", "240.2-C6", "240.2-C7", "240.2-C8"])
def test_oxygen_d1_sends_hypoxemia_failures_to_review(failed):
    failure = _result(failed, "requirement", "not_met")
    assert route([MET, failure, _result("240.2-D1", "discretionary", "met")])[0] == "needs_human_review"
    assert route([MET, failure, _result("240.2-D1", "discretionary", "not_applicable")])[0] == "deny"


@pytest.mark.parametrize(
    "failed, kind", [("240.2-X2", "exclusion"), ("240.2-C2", "documentation"), ("240.2-C4", "requirement")]
)
def test_oxygen_d1_does_not_cancel_exclusions_or_testing_rules(failed, kind):
    assert route([_result(failed, kind, "not_met"), _result("240.2-D1", "discretionary", "met")])[0] == "deny"


@pytest.mark.parametrize("discretionary", ["100.1-D1", "100.1-D2"])
@pytest.mark.parametrize(
    "d4, outcome", [("not_met", "deny"), ("met", "needs_human_review"), ("missing_evidence", "needs_human_review")]
)
def test_bariatric_d4(discretionary, d4, outcome):
    criteria = [_result(discretionary, "discretionary", "met"), _result("100.1-D4", "requirement", d4)]
    assert route(criteria)[0] == outcome


@pytest.mark.parametrize(
    "ced, outcome",
    [("met", "needs_human_review"), ("missing_evidence", "needs_human_review"), ("not_applicable", "deny")],
)
def test_ced_in_play_goes_to_review_even_with_a_failure(ced, outcome):
    assert route([_result("240.4-C5", "requirement", "not_met"), _result("240.4-C8", "ced", ced)])[0] == outcome


def test_ced_not_met_never_denies_or_approves():
    assert route([MET, _result("240.4-C8", "ced", "not_met")])[0] == "needs_human_review"


def test_approve_needs_a_requirement_met():
    assert route([MET])[0] == "approve"
    assert route([_result("240.2-C1", "requirement", "not_applicable")])[0] == "needs_human_review"


def _routes(c5, c6, c7, c8, c1="met"):
    statuses = {"240.2-C1": c1, "240.2-C5": c5, "240.2-C6": c6, "240.2-C7": c7, "240.2-C8": c8}
    return [_result(cid, "requirement", status) for cid, status in statuses.items()]


@pytest.mark.parametrize(
    "routes, outcome",
    [
        (("met", "not_met", "not_met", "not_met"), "approve"),
        (("not_met", "not_applicable", "not_applicable", "met"), "approve"),
        # home_oxygen-010 in the first baseline: the reading's conditions are unknown, only C8 fails.
        (("missing_evidence", "missing_evidence", "missing_evidence", "not_met"), "needs_human_review"),
        (("not_met", "missing_evidence", "not_applicable", "not_met"), "needs_human_review"),
        (("not_met", "not_met", "not_met", "not_met"), "deny"),
        (("not_met", "not_applicable", "not_applicable", "not_met"), "deny"),
    ],
)
def test_oxygen_routes_are_alternatives(routes, outcome):
    assert make_decision("home_oxygen-001", _routes(*routes), 0.9).outcome == outcome


@pytest.mark.parametrize("failed, kind", [("240.2-C2", "documentation"), ("240.2-C4", "requirement"), ("240.2-X2", "exclusion")])
def test_a_met_route_does_not_excuse_other_failures(failed, kind):
    criteria = _routes("met", "not_met", "not_met", "not_met") + [_result(failed, kind, "not_met")]
    assert route(criteria)[0] == "deny"


def test_no_hypoxemia_at_all_still_denies_with_a_route_missing():
    assert route(_routes("not_met", "missing_evidence", "not_applicable", "not_met", c1="not_met"))[0] == "deny"


def test_schema_rejects_a_deny_based_only_on_an_excused_route():
    criteria = _routes("missing_evidence", "not_applicable", "not_applicable", "not_met")
    with pytest.raises(ValueError, match="deny needs"):
        Decision(case_id="home_oxygen-001", outcome="deny", criteria=criteria, confidence=0.5, rationale="test")


ISSUE = CriticIssue(criterion_id="240.2-C2", problem="wrong_status", explanation="test")


@pytest.mark.parametrize(
    "criteria, confidence, issues, pauses",
    [
        ([MET], MIN_CONFIDENCE, [], False),
        ([MET], MIN_CONFIDENCE - 0.01, [], True),
        ([MET], 1.0, [ISSUE], True),
        ([_result("240.2-C2", "requirement", "not_met")], 1.0, [], False),
        ([_result("240.2-C2", "requirement", "missing_evidence")], 1.0, [], True),
    ],
)
def test_only_clear_cases_close_without_a_person(criteria, confidence, issues, pauses):
    decision = make_decision("home_oxygen-001", criteria, confidence)
    assert bool(pause_reasons(decision, issues)) == pauses
