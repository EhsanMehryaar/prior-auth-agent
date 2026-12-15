"""Graph wiring, with a fake LLM that replays the gold labels. Says nothing about LLM accuracy."""

import json

import pytest

from src.agent.graph import build_graph
from src.agent.run import CASES, all_case_ids, gold_outcome, load_request, run_cases, summarize
from src.schemas import Case, CriteriaFindings, CriterionFinding, Decision, ExtractedFacts


def _gold(case_id) -> Decision:
    return Decision.model_validate_json((CASES / f"{case_id}.gold.json").read_text())


class GoldLLM:
    """Answers with the case's own facts and gold findings, optionally altered."""

    def __init__(self, change=lambda findings: findings):
        self.change = change

    def complete(self, system, user, schema):
        data = json.loads(user)
        if schema is ExtractedFacts:
            # The request must not leak the facts the LLM is supposed to extract.
            assert set(data) == {"case_id", "synthetic", "requested_service", "notes"}
            case = json.loads((CASES / f"{data['case_id']}.json").read_text())
            return ExtractedFacts(**{k: case[k] for k in ExtractedFacts.model_fields})
        assert schema is CriteriaFindings
        fields = set(CriterionFinding.model_fields)
        findings = [CriterionFinding(**c.model_dump(include=fields)) for c in _gold(data["case"]["case_id"]).criteria]
        return CriteriaFindings(findings=self.change(findings))


def _run(case_id, change=lambda findings: findings):
    return build_graph(GoldLLM(change)).invoke({"request": load_request(case_id)})


@pytest.mark.parametrize("case_id", all_case_ids())
def test_graph_runs_end_to_end(case_id):
    state = _run(case_id)
    assert state["case"] == Case.model_validate_json((CASES / f"{case_id}.json").read_text())
    assert state["decision"].outcome == gold_outcome(case_id)
    assert {c.criterion_id for c in state["decision"].criteria} == {c.criterion_id for c in _gold(case_id).criteria}


def test_a_skipped_criterion_goes_to_review():
    decision = _run("cpap-001", lambda fs: [f for f in fs if f.criterion_id != "240.4-C5"])["decision"]
    assert decision.outcome == "needs_human_review"
    assert "240.4-C5" in decision.rationale


def test_a_failure_without_a_patient_quote_cannot_deny():
    def drop_quote(findings):
        return [f.model_copy(update={"patient_quote": None}) if f.status == "not_met" else f for f in findings]

    assert _run("cpap-004", drop_quote)["decision"].outcome == "needs_human_review"


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda fs: fs + [fs[0].model_copy(update={"criterion_id": "240.4-C99"})], "not in the policy"),
        (lambda fs: fs + fs[:1], "more than one finding"),
    ],
)
def test_invented_or_repeated_criteria_are_rejected(change, message):
    with pytest.raises(ValueError, match=message):
        _run("cpap-001", change)


def test_run_cases_reports_crashes_and_keeps_going(capsys):
    def fail_on_cpap(findings):
        if findings[0].criterion_id.startswith("240.4"):
            raise RuntimeError("boom")
        return findings

    results = run_cases(build_graph(GoldLLM(fail_on_cpap)), ["cpap-001", "home_oxygen-011"])
    assert summarize(results) == {"cases": 2, "crashes": 1, "outcome_matches": 1}
    assert "boom" in results[0]["error"]
    assert "CRASHED" in capsys.readouterr().out
