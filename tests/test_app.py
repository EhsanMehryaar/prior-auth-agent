"""The reviewer screen, run headless. Never calls Claude."""

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.agent.checkpoint import open_checkpoints
from src.agent.llm import StepFailed
from src.agent.quotes import quote_in_policy, quote_in_record
from src.agent.run import CASES, all_case_ids, load_request
from src.retrieval.ingest import load_chunks
from src.schemas import Decision, Judgement
from tests.test_graph import GoldLLM

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))

import review  # noqa: E402


def _gold(case_id) -> Decision:
    return Decision.model_validate_json((CASES / f"{case_id}.gold.json").read_text())


@pytest.fixture(autouse=True)
def checkpoints(monkeypatch, tmp_path):
    """Keep test runs out of the real checkpoint file."""
    monkeypatch.setattr(review, "open_checkpoints", lambda: open_checkpoints(tmp_path / "runs.sqlite"))


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(review, "live_runs_available", lambda: False)
    at = AppTest.from_file(str(APP / "main.py"), default_timeout=60).run()
    assert not at.exception
    return at


def test_every_case_opens(app):
    for service in ("cpap", "home_oxygen", "bariatric_surgery"):
        app.selectbox[0].set_value(service).run()
        for case_id in [i for i in all_case_ids() if i.startswith(service)]:
            app.selectbox[1].set_value(case_id).run()
            assert not app.exception, case_id
            text = " ".join(m.value for m in app.markdown)
            assert all(f"**{c.criterion_id}**" in text for c in _gold(case_id).criteria), case_id


def test_no_live_button_without_a_key(app):
    assert not app.button


def _open(app, service, case_id):
    app.selectbox[0].set_value(service).run()
    app.selectbox[1].set_value(case_id).run()
    assert not app.exception


def test_a_saved_pause_shows_its_reason(app):
    _open(app, "home_oxygen", "home_oxygen-026")
    assert any("Paused" in m.value for m in app.markdown)
    assert any("Confidence is 4%" in t.value for t in app.text)


def test_a_saved_case_shows_what_the_critic_changed(app):
    _open(app, "home_oxygen", "home_oxygen-007")
    assert app.info[0].value == "The critic changed this outcome from approve to deny."
    assert any("4 issue(s) raised" in e.label for e in app.expander)


def _click_run(monkeypatch, llm):
    monkeypatch.setattr(review, "live_runs_available", lambda: True)
    monkeypatch.setattr("src.agent.llm.get_llm", lambda: llm)
    at = AppTest.from_file(str(APP / "main.py"), default_timeout=60).run()
    at.button[0].click().run()
    assert not at.exception
    return at


def test_live_run_replaces_the_saved_result(monkeypatch):
    at = _click_run(monkeypatch, GoldLLM())
    assert any("Live run." in c.value for c in at.caption)
    assert [b.value for b in at.success] == ["**Closed by the agent: approve**", "**Approve**"]


def _button(at, label):
    return next(b for b in at.button if b.label == label)


def test_a_low_confidence_case_pauses_and_the_reviewer_closes_it(monkeypatch):
    at = _click_run(monkeypatch, GoldLLM(confidence=0.4))
    assert any("Paused" in m.value for m in at.markdown)
    assert any("Confidence is 40%" in t.value for t in at.text)

    _button(at, "Approve").click().run()
    assert at.error[0].value == "Add a short reason first."

    note = next(t for t in at.text_input if t.label == "Why?")
    note.set_value("Checked the sleep study.")
    _button(at, "Approve").click().run()
    assert not at.exception
    assert at.success[0].value == "**Closed by a reviewer: approve**"
    assert any("Checked the sleep study." in t.value for t in at.text)


def test_failed_live_run_says_so_and_keeps_the_saved_result(monkeypatch):
    def boom(findings):
        raise RuntimeError("boom")

    at = _click_run(monkeypatch, GoldLLM(boom))
    assert "boom" in at.error[0].value
    assert any("Saved result" in c.value for c in at.caption)


def test_a_technical_failure_pauses_with_the_reason_and_no_decision(monkeypatch):
    class JudgeDown(GoldLLM):
        def complete(self, system, user, schema, repair=None):
            if schema is Judgement:
                raise StepFailed("Claude did not answer in time, even after retries.")
            return super().complete(system, user, schema, repair)

    at = _click_run(monkeypatch, JudgeDown())
    assert any("Paused" in m.value for m in at.markdown)
    assert any("did not answer in time" in t.value for t in at.text)
    assert not at.success and not at.error  # no approve or deny banner
    assert any("240.4-C5" in m.value for m in at.markdown)  # what it had found is still shown

    next(t for t in at.text_input if t.label == "Why?").set_value("Reviewed by hand.")
    _button(at, "Deny").click().run()
    assert not at.exception and at.error[0].value == "**Closed by a reviewer: deny**"


def test_an_interrupted_run_can_be_continued(monkeypatch):
    crash = [True]

    def die_once(findings):
        if crash:
            crash.pop()
            raise RuntimeError("boom")
        return findings

    llm = GoldLLM(die_once)
    at = _click_run(monkeypatch, llm)
    assert "stopped partway" in at.warning[0].value
    _button(at, "Continue that run").click().run()
    assert not at.exception
    at.run()
    assert at.success[0].value == "**Closed by the agent: approve**" and not at.warning
    assert llm.calls.count("extract") == 1  # the finished step was not paid for twice


def test_search_tab(app):
    try:
        from src.retrieval.rerank import _load

        _load()
    except Exception as exc:
        pytest.skip(f"search models unavailable: {exc}")
    app.text_input[0].set_value("stomach balloon").run()
    assert not app.exception
    assert any("**100.1-X3**" in m.value for m in app.markdown)


def test_saved_run_covers_every_case():
    assert set(review.load_saved_run()) == set(all_case_ids())


def test_no_saved_run_is_not_an_error(tmp_path):
    assert review.load_saved_run(tmp_path / "none.json") == {}


@pytest.mark.parametrize("case_id", all_case_ids())
def test_drivers_explain_every_outcome(case_id):
    decision = _gold(case_id)
    assert bool(review.drivers(decision)) == (decision.outcome != "approve")
    ordered = review.in_display_order(decision)
    assert len(ordered) == len(decision.criteria)
    assert ordered[: len(review.drivers(decision))] == review.drivers(decision)


def test_quote_checks():
    request = load_request("cpap-001")
    assert quote_in_record("AHI 11 events\n per hour", request)
    assert not quote_in_record("AHI 12 events per hour", request)
    chunk = load_chunks()[0]
    assert quote_in_policy(chunk.text[:80], chunk)
    assert not quote_in_policy("made up", chunk)
