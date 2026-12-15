"""The eval harness, with a fake Claude that answers from the gold labels. Costs nothing."""

import json

import pytest

from evals import run_evals
from evals.citations import CitationGrade, CitationGrades
from evals.metrics import DEV_CASES, evaluate, outcome_tag, status_tag
from evals.recording import RecordedLLM, Recording
from src.agent import graph as graph_module
from src.agent import usage
from src.agent.llm import StepFailed
from src.agent.run import all_case_ids
from tests.test_graph import GoldLLM

CASES = ["bariatric_surgery-004", "cpap-001", "home_oxygen-010"]  # deny, approve, missing evidence


class FakeClaude(GoldLLM):
    """GoldLLM that also grades citations and reports usage."""

    def complete(self, system, user, schema, repair=None):
        usage.note(usage.Call(model="claude-sonnet-5-5", input_tokens=1000, output_tokens=100, seconds=2.0))
        if schema is CitationGrades:
            self.calls.append("grade")
            ids = [f["criterion_id"] for f in json.loads(user)["findings"]]
            return CitationGrades(
                grades=[CitationGrade(criterion_id=i, patient_quote_supports=True, policy_quote_supports=True, explanation="ok") for i in ids]
            )
        return super().complete(system, user, schema, repair)


@pytest.fixture
def evals(monkeypatch, tmp_path):
    """run(*flags) runs the harness on three cases in a temporary folder."""
    llm = FakeClaude()
    monkeypatch.setattr(run_evals, "RECORDINGS", tmp_path)
    monkeypatch.setattr(run_evals, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(run_evals, "case_ids", lambda name: CASES)
    monkeypatch.setattr(run_evals, "recall_at_5", lambda: 1.0)
    monkeypatch.setattr(run_evals, "get_llm", lambda model: evals.llm)

    def evals(*flags):
        return run_evals.main(["--set", "gold", *flags])

    evals.llm, evals.path = llm, tmp_path
    return evals


def test_nothing_is_spent_without_yes(evals, capsys):
    assert evals() == 2
    assert evals.llm.calls == [] and "Nothing was run" in capsys.readouterr().out


def test_a_run_is_recorded_and_the_check_replays_it_without_claude(evals):
    assert evals("--yes") == 0
    asked = len(evals.llm.calls)
    assert asked == 5 * len(CASES)
    report = json.loads((evals.path / "reports" / "gold.json").read_text())
    overall = report["metrics"]["overall"]
    assert overall["outcome_accuracy"]["rate"] == overall["criterion_accuracy"]["rate"] == 1
    assert overall["missing_evidence_to_human"] == {"hits": 1, "total": 1, "rate": 1.0}
    assert overall["cost_per_case"] == pytest.approx(4 * 0.003)
    assert "Outcomes matching gold" in (evals.path / "reports" / "gold.md").read_text()

    evals.llm = None  # any call to Claude would now fail
    assert evals("--check") == 0
    assert evals("--yes") == 0


def test_a_changed_prompt_makes_the_check_fail_and_a_rerun_asks_only_for_what_changed(evals, monkeypatch, capsys):
    evals("--yes")
    evals.llm.calls.clear()
    original = graph_module.load_prompt
    monkeypatch.setattr(graph_module, "load_prompt", lambda name: original(name) + (" Be careful." if name == "judge" else ""))
    assert evals("--check") == 1
    assert "out of date" in capsys.readouterr().out
    assert evals.llm.calls == []
    assert evals("--yes") == 0
    assert evals.llm.calls == ["judge"] * len(CASES)


def test_worse_rules_fail_the_check_and_then_the_gate(evals, monkeypatch, capsys):
    evals("--yes")
    monkeypatch.setattr("src.agent.decide.hard_failures", lambda criteria: [])
    assert evals("--check") == 1  # the judge is told the outcome, so a new outcome is a new request
    assert "out of date" in capsys.readouterr().out
    assert evals("--yes") == 1
    assert "outcome_accuracy is 0.6667" in capsys.readouterr().out


def test_a_regression_that_changes_no_request_fails_the_gate(evals, monkeypatch, capsys):
    evals("--yes")
    monkeypatch.setattr("evals.citations.quote_in_policy", lambda quote, chunk: False)
    assert evals("--check") == 1
    assert "quotes_exact is 0.0" in capsys.readouterr().out


def test_an_outage_keeps_the_paid_answers_and_writes_no_report(evals):
    class JudgeDown(FakeClaude):
        def complete(self, system, user, schema, repair=None):
            if schema.__name__ == "Judgement":
                raise StepFailed("down")
            return super().complete(system, user, schema, repair)

    evals.llm = JudgeDown()
    assert evals("--yes") == 1
    assert not (evals.path / "reports" / "gold.json").exists()
    evals.llm = FakeClaude()
    assert evals("--yes") == 0
    assert set(evals.llm.calls) == {"judge", "grade"}


def test_repeated_requests_replay_in_order(tmp_path):
    from src.agent.llm import BadAnswer
    from src.schemas import Judgement

    class Flaky:
        answers = [BadAnswer("empty"), Judgement(confidence=0.9, reason="x")]

        def complete(self, *_):
            answer = self.answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

    user = json.dumps({"case_id": "cpap-001"})
    recording = Recording(tmp_path / "r.json")
    for llm in (Flaky(), None):
        recorded = RecordedLLM(recording, "m", llm)
        with pytest.raises(BadAnswer, match="empty"):
            recorded.complete("s", user, Judgement)
        assert recorded.complete("s", user, Judgement).confidence == 0.9
        recording.save(finished={"cpap-001"})
        recording = Recording(tmp_path / "r.json")


@pytest.mark.parametrize(
    "gold, got, tag",
    [
        ("deny", "approve", "wrong_approval"),
        ("approve", "deny", "wrong_denial"),
        ("needs_human_review", "deny", "denied_instead_of_review"),
        ("needs_human_review", "approve", "approved_instead_of_review"),
        ("approve", "needs_human_review", "needless_review"),
        ("approve", None, "no_decision"),
        ("deny", "deny", None),
    ],
)
def test_outcome_tags(gold, got, tag):
    assert outcome_tag(gold, got) == tag


@pytest.mark.parametrize(
    "gold, got, tag",
    [
        ("missing_evidence", "met", "assumed_a_missing_fact"),
        ("met", "missing_evidence", "missed_the_evidence"),
        ("met", "not_met", "misjudged_met_or_not"),
        ("not_applicable", "met", "applicability"),
        ("met", None, "criterion_not_judged"),
    ],
)
def test_status_tags(gold, got, tag):
    assert status_tag(gold, got) == tag


def test_the_week_6_run_scores_what_its_report_says():
    saved = json.loads((run_evals.Path(run_evals.__file__).parent / "reports" / "week6_sonnet.json").read_text())
    metrics = evaluate(saved["results"])
    overall = metrics["overall"]
    assert overall["outcome_accuracy"]["hits"] == 31 and overall["outcome_accuracy_before_critic"]["hits"] == 28
    assert overall["criterion_accuracy"] == {"hits": 302, "total": 324, "rate": 0.9321}
    assert sum(metrics["failure_modes"].values()) == 22


def test_gate_reads_a_missing_number_as_a_failure():
    assert run_evals.check_gate({"a": {"rate": None}}, {"min": {"a": 0.5}, "max": {}})
    assert run_evals.check_gate({"a": {"rate": 0.5}, "b": 0}, {"min": {"a": 0.5}, "max": {"b": 0}}) == []


def test_dev_cases_are_all_in_the_gold_set():
    assert DEV_CASES <= set(all_case_ids()) and len(DEV_CASES) == 31
