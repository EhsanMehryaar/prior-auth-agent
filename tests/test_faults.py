"""Break things on purpose and check that the run recovers, or pauses without a decision.

The faults are injected below the real client, as HTTP responses, so the SDK's retries and
our limits both run. Claude is faked: nothing here costs money.
"""

import json
import subprocess
import sys
import threading
from pathlib import Path

import anthropic
import httpx2
import pytest

from src.agent import graph as graph_module
from src.agent import reliability
from src.agent.checkpoint import open_checkpoints
from src.agent.graph import build_graph, thread
from src.agent.llm import MAX_RETRIES, ClaudeLLM, make_client
from src.agent.run import all_case_ids, gold_outcome, load_request, run_cases, summarize
from src.schemas import CriteriaFindings, CriticReview, ExtractedFacts, Judgement
from tests.test_graph import GoldLLM

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = {
    json.dumps(anthropic.transform_schema(s), sort_keys=True): s
    for s in (ExtractedFacts, CriteriaFindings, CriticReview, Judgement)
}


def error(status, **headers):
    return lambda request: httpx2.Response(
        status, headers=headers, json={"type": "error", "error": {"type": "test", "message": f"injected {status}"}}
    )


def timeout(request):
    raise httpx2.ReadTimeout("injected", request=request)


def dropped(request):
    raise httpx2.ConnectError("injected", request=request)


def reply(text, stop_reason="end_turn"):
    content = [{"type": "text", "text": text}] if text else []
    return lambda request: httpx2.Response(
        200,
        json={
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "fake",
            "content": content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 5},
        },
    )


class FakeServer:
    """Stands in for the Claude API: serves the faults in order, then answers from the gold labels.

    only: inject the faults into calls for this schema, and answer every other call normally.
    """

    def __init__(self, faults=(), only=None, gold=None):
        self.faults = list(faults)
        self.only = only
        self.gold = gold or GoldLLM()
        self.requests = []
        self.lock = threading.Lock()

    def __call__(self, request):
        body = json.loads(request.content)
        schema = SCHEMAS[json.dumps(body["output_config"]["format"]["schema"], sort_keys=True)]
        with self.lock:
            self.requests.append(body)
            fault = self.faults.pop(0) if self.faults and self.only in (None, schema) else None
        if fault:
            return fault(request)
        return reply(self.gold.complete(body["system"], body["messages"][0]["content"], schema).model_dump_json())(request)


@pytest.fixture(autouse=True)
def waits(monkeypatch):
    """Record the waits between retries instead of sleeping."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    slept = []
    monkeypatch.setattr("time.sleep", slept.append)
    return slept


def _llm(server):
    return ClaudeLLM(make_client(transport=httpx2.MockTransport(server)))


def _invoke(server, case_id="cpap-001"):
    return build_graph(_llm(server)).invoke({"request": load_request(case_id)}, thread(case_id))


def _assert_paused_without_a_decision(state, step, reason):
    assert state["failure"].step == step and reason in state["failure"].reason
    assert "decision" not in state and "final" not in state
    assert reason in state["__interrupt__"][0].value["reasons"][0]


# Retries


def html(request):
    """A proxy's error page, sent as a success."""
    return httpx2.Response(200, html="<html>Bad gateway</html>")


def cut(request):
    """The connection drops halfway through the answer."""

    class Body(httpx2.SyncByteStream):
        def __iter__(self):
            yield b'{"id": "msg'
            raise httpx2.RemoteProtocolError("injected", request=request)

    return httpx2.Response(200, headers={"content-type": "application/json"}, stream=Body())


@pytest.mark.parametrize("fault", [timeout, dropped, cut, error(429), error(500), error(529)])
def test_a_temporary_fault_is_retried(fault, waits):
    state = _invoke(FakeServer([fault] * MAX_RETRIES))
    assert state["final"].outcome == "approve" and state["repairs"] == []
    assert len(waits) == MAX_RETRIES
    assert waits == sorted(waits) and waits[-1] > 2 * waits[0]  # longer each time


def test_the_servers_wait_is_respected_up_to_a_limit(waits):
    _invoke(FakeServer([error(429, **{"retry-after": "20"})]))
    assert waits == [20]
    waits.clear()
    server = FakeServer([error(429, **{"retry-after": "3600"})])
    _assert_paused_without_a_decision(_invoke(server), "extract_facts", "rate limit")
    assert waits == [] and len(server.requests) == 1


@pytest.mark.parametrize(
    "fault, reason", [(timeout, "in time"), (dropped, "reached"), (error(429), "rate limit"), (error(529), "529")]
)
@pytest.mark.parametrize(
    "schema, step", [(ExtractedFacts, "extract_facts"), (CriteriaFindings, "check_criteria"), (CriticReview, "critic"), (Judgement, "judge")]
)
def test_a_lasting_fault_pauses_the_case(fault, reason, schema, step):
    server = FakeServer([fault] * 50, only=schema)
    _assert_paused_without_a_decision(_invoke(server), step, reason)
    assert 50 - len(server.faults) == MAX_RETRIES + 1


def test_a_bad_key_stops_the_run_instead_of_pausing_every_case():
    with pytest.raises(anthropic.AuthenticationError):
        _invoke(FakeServer([error(401)]))


@pytest.mark.parametrize("fault", [html, lambda request: httpx2.Response(200, json={"odd": 1})])
def test_a_reply_that_is_not_from_claude_is_asked_again(fault):
    assert _invoke(FakeServer([fault]))["final"].outcome == "approve"
    _assert_paused_without_a_decision(_invoke(FakeServer([fault] * 50)), "extract_facts", "unusable")


# Repairs

BAD_ANSWERS = {
    "not JSON": reply("Sure! Here you go: {"),
    "wrong fields": reply('{"answer": 1}'),
    "empty": reply(""),
    "cut off": reply('{"findings": [', stop_reason="max_tokens"),
}


@pytest.mark.parametrize("fault", BAD_ANSWERS.values(), ids=BAD_ANSWERS)
@pytest.mark.parametrize("schema", [ExtractedFacts, CriteriaFindings, CriticReview, Judgement])
def test_a_malformed_answer_is_repaired(fault, schema):
    state = _invoke(FakeServer([fault, fault], only=schema))
    assert state["final"].outcome == "approve"
    assert len(state["repairs"]) == 2 and state["calls"] == 6


def test_a_repair_shows_claude_its_answer_and_the_error():
    server = FakeServer([reply('{"confidence": 7, "reason": "sure"}')], only=Judgement)
    _invoke(server)
    original, bad, fix = server.requests[-1]["messages"]
    assert original == server.requests[-2]["messages"][0]
    assert bad == {"role": "assistant", "content": '{"confidence": 7, "reason": "sure"}'}
    assert "confidence: Input should be less than or equal to 1" in fix["content"]


def test_lasting_garbage_pauses_the_case():
    server = FakeServer([reply("nope")] * 50, only=Judgement)
    _assert_paused_without_a_decision(_invoke(server), "judge", "still unusable after 2 repairs")
    assert 50 - len(server.faults) == reliability.MAX_REPAIRS + 1


def test_a_refusal_pauses_without_asking_again():
    server = FakeServer([reply("", stop_reason="refusal")] * 50, only=CriticReview)
    _assert_paused_without_a_decision(_invoke(server), "critic", "declined")
    assert len(server.faults) == 49


def _finding(criterion_id):
    return dict(criterion_id=criterion_id, status="not_met", patient_quote="x", policy_quote="x", reasoning="x")


BROKEN_RULES = [
    (CriteriaFindings, {"findings": [_finding("240.4-C99")]}, "not in the policy: ['240.4-C99']"),
    (CriteriaFindings, {"findings": [_finding("240.4-C5")] * 2}, "more than one finding"),
    (CriticReview, {"issues": [dict(criterion_id="240.4-C99", problem="wrong_status", explanation="x")]}, "not in the policy"),
]


@pytest.mark.parametrize("schema, answer, problem", BROKEN_RULES)
def test_an_invented_or_repeated_criterion_is_repaired_or_pauses(schema, answer, problem):
    fault = reply(json.dumps(answer))
    state = _invoke(FakeServer([fault], only=schema))
    assert state["final"].outcome == "approve" and problem in state["repairs"][0]

    step = "critic" if schema is CriticReview else "check_criteria"
    _assert_paused_without_a_decision(_invoke(FakeServer([fault] * 50, only=schema)), step, problem)


# Limits


def test_a_case_stops_at_its_call_limit(monkeypatch):
    monkeypatch.setattr(graph_module, "MAX_CALLS", 3)
    server = FakeServer()
    _assert_paused_without_a_decision(_invoke(server), "judge", "limit")
    assert len(server.requests) == 3


def test_the_longest_normal_run_fits_the_limits():
    issue = [{"criterion_id": "240.4-C5", "problem": "wrong_status", "explanation": "test"}]
    state = _invoke(FakeServer(gold=GoldLLM(critic=[issue] * 5)))
    assert state["calls"] == 8 < reliability.MAX_CALLS
    assert "failure" not in state and state["decision"].outcome == "approve"


# The policy file


def _fail_reads(monkeypatch, times, exc):
    real, left = graph_module.load_chunks, [None] * times

    def load():
        if left:
            left.pop()
            raise exc
        return real()

    monkeypatch.setattr(graph_module, "load_chunks", load)


def test_a_failed_policy_read_is_retried_then_pauses(monkeypatch):
    _fail_reads(monkeypatch, 2, OSError("disk"))
    assert _invoke(FakeServer())["final"].outcome == "approve"
    _fail_reads(monkeypatch, 3, OSError("disk"))
    _assert_paused_without_a_decision(_invoke(FakeServer()), "retrieve_policy", "disk")


def test_a_damaged_policy_file_pauses(monkeypatch):
    _fail_reads(monkeypatch, 1, ValueError("bad line"))
    _assert_paused_without_a_decision(_invoke(FakeServer()), "retrieve_policy", "damaged")


# The process dies

KILLED = """
import os, sys
from pathlib import Path
sys.path.insert(0, "app")
import review
from src.agent.checkpoint import open_checkpoints
from src.agent.run import load_request
from src.schemas import Judgement
from tests.test_graph import GoldLLM

class Dies(GoldLLM):
    def complete(self, system, user, schema, repair=None):
        if schema is Judgement:
            os._exit(9)
        return super().complete(system, user, schema, repair)

review.open_checkpoints = lambda: open_checkpoints(Path(sys.argv[1]))
list(review.stream_run(Dies(), load_request("cpap-001")))
"""


def test_a_killed_run_continues_from_its_last_finished_step(tmp_path):
    path = tmp_path / "runs.sqlite"
    assert subprocess.run([sys.executable, "-c", KILLED, str(path)], cwd=ROOT).returncode == 9
    llm = GoldLLM()
    with open_checkpoints(path) as saver:
        state = build_graph(llm, saver).invoke(None, thread("cpap-001"))
    assert llm.calls == ["judge"]
    assert state["final"].outcome == "approve" and state["calls"] == 4


# Every case


@pytest.mark.parametrize("lasting", [False, True])
def test_every_case_survives(lasting):
    """Temporary faults leave every outcome right. Lasting ones pause every case and decide none."""
    ids = all_case_ids()
    faults = [timeout, error(529), reply("nope"), error(429), reply('{"answer": 1}')]
    if lasting:
        results = run_cases(build_graph(_llm(FakeServer([error(529)] * 10_000))), ids)
    else:
        results = [run_cases(build_graph(_llm(FakeServer(faults))), [i])[0] for i in ids]
    summary = summarize(results)
    assert summary["crashes"] == 0 and summary["closed_wrong"] == 0
    if lasting:
        assert summary["failed_steps"] == summary["paused"] == len(ids)
        assert all(r["outcome"] is None for r in results)
    else:
        assert summary["failed_steps"] == 0 and summary["repairs"] == 2 * len(ids)
        assert [r["outcome"] for r in results] == [gold_outcome(i) for i in ids]
