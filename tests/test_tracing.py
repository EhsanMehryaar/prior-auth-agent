"""Traces go to memory here, through the real Langfuse client. Nothing leaves the machine."""

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from src.agent import tracing
from src.agent.graph import build_graph
from src.agent.run import run_cases
from tests.test_faults import FakeServer, _llm
from tests.test_graph import GoldLLM

turn_on = tracing.turn_on  # the real one; conftest replaces it


@pytest.fixture
def spans(monkeypatch):
    exporter = InMemorySpanExporter()
    monkeypatch.setattr(tracing, "_client", None)
    assert turn_on(
        public_key="pk-lf-test", secret_key="sk-lf-test", base_url="http://localhost:1",
        span_exporter=exporter, tracer_provider=TracerProvider(),
    )

    def finished():
        tracing._client.flush()
        return exporter.get_finished_spans()

    # Scores go over HTTP, not through the exporter.
    monkeypatch.setattr(tracing._client, "create_score", lambda **score: scores.append(score))
    scores = []
    finished.scores = scores
    yield finished
    tracing.turn_off()


def test_a_case_is_one_trace_with_a_span_per_step_and_call(spans):
    run_cases(build_graph(_llm(FakeServer())), ["cpap-001", "cpap-004"])
    by_trace = {}
    for s in spans():
        by_trace.setdefault(s.context.trace_id, []).append(s)
    assert len(by_trace) == 2
    for trace in by_trace.values():
        by_id = {s.context.span_id: s for s in trace}
        parent = {s.name: by_id[s.parent.span_id].name if s.parent else None for s in trace}
        assert parent == {
            "prior-auth case": None,
            **dict.fromkeys(["extract_facts", "retrieve_policy", "check_criteria", "critic", "judge"], "prior-auth case"),
            "ExtractedFacts": "extract_facts",
            "CriteriaFindings": "check_criteria",
            "CriticReview": "critic",
            "Judgement": "judge",
        }


def test_nothing_is_traced_when_off(monkeypatch):
    monkeypatch.setattr(tracing, "_client", None)
    with tracing.observe("x") as observation:
        observation.update(output="fine")
    assert run_cases(build_graph(GoldLLM()), ["cpap-001"])[0]["outcome"] == "approve"
