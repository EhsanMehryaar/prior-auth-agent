"""Graph wiring, with a fake LLM that replays the gold labels. Says nothing about LLM accuracy."""

import json

import pytest
from langgraph.types import Command

from src.agent.checkpoint import open_checkpoints
from src.agent.graph import build_graph, thread
from src.agent.quotes import quote_in_record
from src.agent.run import CASES, all_case_ids, gold_outcome, load_request, run_cases, summarize
from src.schemas import (
    Case,
    CriteriaFindings,
    CriterionFinding,
    CriticIssue,
    CriticReview,
    Decision,
    ExtractedFacts,
    Judgement,
)


def _gold(case_id) -> Decision:
    return Decision.model_validate_json((CASES / f"{case_id}.gold.json").read_text())


class GoldLLM:
    """Answers with the case's own facts and gold findings, optionally altered.

    critic: the issues to raise on each pass, in order; none after that.
    revise: turns the current findings into the proposer's answer to the critic.
    """

    def __init__(self, change=lambda findings: findings, critic=(), revise=lambda findings: [], confidence=0.95):
        self.change = change
        self.critic = list(critic)
        self.revise = revise
        self.confidence = confidence
        self.calls = []

    def complete(self, system, user, schema):
        data = json.loads(user)
        if schema is ExtractedFacts:
            self.calls.append("extract")
            # The request must not leak the facts the LLM is supposed to extract.
            assert set(data) == {"case_id", "synthetic", "requested_service", "notes"}
            case = json.loads((CASES / f"{data['case_id']}.json").read_text())
            return ExtractedFacts(**{k: case[k] for k in ExtractedFacts.model_fields})
        if schema is CriticReview:
            self.calls.append("critic")
            return CriticReview(issues=self.critic.pop(0) if self.critic else [])
        if schema is Judgement:
            self.calls.append("judge")
            return Judgement(confidence=self.confidence, reason="test")
        assert schema is CriteriaFindings
        gold = _findings(_gold(data["case"]["case_id"]).criteria)
        if "issues" in data:
            self.calls.append("revise")
            return CriteriaFindings(findings=self.revise(gold))
        self.calls.append("check")
        return CriteriaFindings(findings=self.change(gold))


def _findings(criteria) -> list[CriterionFinding]:
    return [CriterionFinding(**c.model_dump(include=set(CriterionFinding.model_fields))) for c in criteria]


def _invoke(llm, case_id):
    return build_graph(llm).invoke({"request": load_request(case_id)}, thread(case_id))


def _run(case_id, change=lambda findings: findings):
    return _invoke(GoldLLM(change), case_id)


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
    summary = summarize(results)
    assert (summary["cases"], summary["crashes"], summary["outcome_matches"]) == (2, 1, 1)
    assert (summary["paused"], summary["closed_wrong"], summary["paused_without_need"]) == (1, 0, 0)
    assert "boom" in results[0]["error"]
    assert "CRASHED" in capsys.readouterr().out


def _issue(criterion_id="240.4-C5"):
    return CriticIssue(criterion_id=criterion_id, problem="wrong_status", explanation="test")


def _break_c5(findings):
    return [
        f.model_copy(update={"status": "missing_evidence", "patient_quote": None}) if f.criterion_id == "240.4-C5" else f
        for f in findings
    ]


def test_gold_quotes_and_findings_pass_without_a_revision():
    llm = GoldLLM()
    state = _invoke(llm, "cpap-001")
    assert llm.calls == ["extract", "check", "critic", "judge"]
    assert state["final"].decided_by == "agent" and state["final"].outcome == "approve"


def test_the_critic_gets_a_mistake_fixed():
    llm = GoldLLM(_break_c5, critic=[[_issue()]], revise=lambda fs: [f for f in fs if f.criterion_id == "240.4-C5"])
    result = run_cases(build_graph(llm), ["cpap-001"])
    assert llm.calls == ["extract", "check", "critic", "revise", "critic", "judge"]
    assert result[0]["outcome_before_critic"] == "needs_human_review"
    assert result[0]["outcome"] == "approve" and not result[0]["paused"]
    summary = summarize(result)
    assert summary["status_matches"] == summary["status_matches_before_critic"] + 1 == summary["statuses"]


def test_the_loop_stops_after_two_revisions_and_pauses():
    llm = GoldLLM(critic=[[_issue()]] * 5)
    state = _invoke(llm, "cpap-001")
    assert llm.calls.count("revise") == 2 and llm.calls.count("critic") == 3
    assert "final" not in state and state["decision"].outcome == "approve"


def test_an_invented_quote_is_sent_back_without_the_llm_noticing():
    def invent(findings):
        return [f.model_copy(update={"patient_quote": "AHI 99"}) if f.criterion_id == "240.4-C5" else f for f in findings]

    llm = GoldLLM(invent, revise=lambda fs: [f for f in fs if f.criterion_id == "240.4-C5"])
    state = _invoke(llm, "cpap-001")
    assert [i.problem for i in state["reviews"][0].issues] == ["quote_not_found"]
    assert state["reviews"][1].issues == [] and "final" in state


def test_a_critic_issue_on_an_unknown_criterion_is_rejected():
    with pytest.raises(ValueError, match="not in the policy"):
        _invoke(GoldLLM(critic=[[_issue("240.4-C99")]]), "cpap-001")


def test_a_paused_case_survives_a_restart_and_resumes(tmp_path):
    path = tmp_path / "runs.sqlite"
    config = thread("cpap-001")
    with open_checkpoints(path) as saver:
        before = build_graph(GoldLLM(confidence=0.4), saver).invoke({"request": load_request("cpap-001")}, config)
    assert before["__interrupt__"][0].value["reasons"] == ["Confidence is 40%, below the 70% limit."]

    with open_checkpoints(path) as saver:  # a new connection and a graph with no LLM
        graph = build_graph(None, saver)
        assert graph.get_state(config).next == ("human_review",)
        after = graph.invoke(Command(resume={"outcome": "deny", "note": "Not convinced."}), config)
    assert after["final"].model_dump() == {
        "case_id": "cpap-001", "outcome": "deny", "decided_by": "human", "note": "Not convinced."
    }
    assert after["decision"] == before["decision"] and after["case"] == before["case"]


def test_a_bad_answer_leaves_the_case_paused():
    graph, config = build_graph(GoldLLM(confidence=0.4)), thread("cpap-001")
    graph.invoke({"request": load_request("cpap-001")}, config)
    state = graph.invoke(Command(resume={"outcome": "maybe", "note": "x"}), config)
    assert "final" not in state and "maybe" in state["__interrupt__"][0].value["error"]
    assert graph.invoke(Command(resume={"outcome": "approve", "note": "x"}), config)["final"].outcome == "approve"


def test_quotes_may_skip_text_but_not_invent_it():
    request = load_request("cpap-001")
    words = request.notes.split()
    assert quote_in_record(f"{' '.join(words[:5])} ... {' '.join(words[-5:])}", request)
    assert not quote_in_record(f"{' '.join(words[:5])} ... made up", request)
    assert not quote_in_record("...", request)
