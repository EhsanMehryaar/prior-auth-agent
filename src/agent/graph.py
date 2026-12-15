"""The linear agent graph: extract_facts -> retrieve_policy -> check_criteria -> decide.

The critic, judge and human-review steps come in Week 5.

Usage:
    graph = build_graph(llm)
    decision = graph.invoke({"request": request})["decision"]
"""

import json
from pathlib import Path

from langgraph.graph import END, START, StateGraph

from src.agent.decide import make_decision
from src.agent.llm import StructuredLLM
from src.agent.state import AgentState
from src.retrieval.ingest import load_chunks
from src.schemas import Case, CriteriaFindings, CriterionFinding, CriterionResult, ExtractedFacts, PolicyChunk

PROMPTS = Path(__file__).parent / "prompts"


def load_prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text()


def retrieve_policy(state: AgentState) -> dict:
    """Get every criterion for the requested service.

    Filtered by service, not top-k: a decision has to check every criterion, and a
    ranked cut-off could silently drop an exclusion.
    """
    service = state["case"].requested_service.service
    chunks = [c for c in load_chunks() if c.service == service]
    if not chunks:
        raise ValueError(f"no policy criteria for service {service!r}")
    return {"chunks": chunks}


def to_result(chunk: PolicyChunk, finding: CriterionFinding | None) -> CriterionResult:
    """Combine the policy's criterion with the LLM's finding.

    A criterion the LLM skipped, or called met / not met without a patient quote, becomes
    missing_evidence, so an unsupported claim goes to a human instead of driving a decision.
    """
    status = finding.status if finding else "missing_evidence"
    quote = (finding.patient_quote or None) if finding else None
    reasoning = (finding.reasoning if finding else "") or "No reasoning given."
    if finding is None:
        reasoning = "The agent returned no finding for this criterion."
    elif status in ("met", "not_met") and not quote:
        reasoning = f"The agent said {status} without quoting the record: {reasoning}"
        status = "missing_evidence"
    return CriterionResult(
        criterion_id=chunk.criterion_id,
        criterion_type=chunk.criterion_type,
        status=status,
        patient_quote=quote,
        policy_quote=(finding.policy_quote if finding else "") or chunk.text,
        reasoning=reasoning,
    )


def decide(state: AgentState) -> dict:
    return {"decision": make_decision(state["case"].case_id, state["criteria"])}


def build_graph(llm: StructuredLLM):
    def extract_facts(state: AgentState) -> dict:
        request = state["request"]
        facts = llm.complete(load_prompt("extract_facts"), request.model_dump_json(indent=2), ExtractedFacts)
        return {"case": Case(**request.model_dump(), **facts.model_dump())}

    def check_criteria(state: AgentState) -> dict:
        chunks = state["chunks"]
        scored = [c for c in chunks if c.criterion_type != "definition"]
        fields = {"criterion_id", "criterion_type", "section", "threshold", "text"}
        user = json.dumps(
            {
                "case": state["case"].model_dump(mode="json"),
                "criteria": [c.model_dump(include=fields) for c in scored],
                "definitions": [c.model_dump(include=fields) for c in chunks if c.criterion_type == "definition"],
            },
            indent=2,
            ensure_ascii=False,
        )
        findings = llm.complete(load_prompt("check_criteria"), user, CriteriaFindings).findings
        ids = [f.criterion_id for f in findings]
        if len(ids) != len(set(ids)):
            raise ValueError("the LLM returned more than one finding for a criterion")
        by_id = {f.criterion_id: f for f in findings}
        unknown = set(by_id) - {c.criterion_id for c in scored}
        if unknown:
            raise ValueError(f"the LLM returned criteria that are not in the policy: {sorted(unknown)}")
        return {"criteria": [to_result(c, by_id.get(c.criterion_id)) for c in scored]}

    graph = StateGraph(AgentState)
    graph.add_node("extract_facts", extract_facts)
    graph.add_node("retrieve_policy", retrieve_policy)
    graph.add_node("check_criteria", check_criteria)
    graph.add_node("decide", decide)
    graph.add_edge(START, "extract_facts")
    graph.add_edge("extract_facts", "retrieve_policy")
    graph.add_edge("retrieve_policy", "check_criteria")
    graph.add_edge("check_criteria", "decide")
    graph.add_edge("decide", END)
    return graph.compile()
