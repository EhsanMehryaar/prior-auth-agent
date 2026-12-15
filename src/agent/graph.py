"""The agent graph.

extract_facts -> retrieve_policy -> check_criteria -> critic -> judge -> finalize
                                                      |  ^         |
                                          revise_criteria          -> human_review (pauses)

The critic can send the findings back twice. The judge applies the decision rules and
scores confidence. Unless the case is clear, the run pauses until a person answers.

Any step that gives up (see reliability.py) also goes to human_review, with the reason and no
decision. If the process dies instead, graph.invoke(None, thread(case_id)) continues the run
from its last finished step, if it was started with durability="sync".

Usage:
    graph = build_graph(llm)
    state = graph.invoke({"request": request}, thread(case_id))
    if "final" not in state:  # paused
        state = graph.invoke(Command(resume={"outcome": "deny", "note": "..."}), thread(case_id))
"""

import json
import time
from collections.abc import Callable
from pathlib import Path

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import ValidationError

from src.agent import tracing
from src.agent.checkpoint import serializer
from src.agent.decide import make_decision, pause_reasons, route
from src.agent.llm import StepFailed, StructuredLLM, describe
from src.agent.quotes import quote_issues
from src.agent.reliability import MAX_CALLS, Asker
from src.agent.state import AgentState
from src.retrieval.ingest import load_chunks
from src.schemas import (
    Case,
    CriteriaFindings,
    CriterionFinding,
    CriterionResult,
    CriticIssue,
    CriticReview,
    ExtractedFacts,
    FinalDecision,
    HumanReview,
    Judgement,
    PolicyChunk,
    StepFailure,
)

PROMPTS = Path(__file__).parent / "prompts"
MAX_REVISIONS = 2
MAX_STEPS = 15  # a backstop for a wiring mistake; the longest run takes 10
READ_WAITS = (0.5, 1.0)  # seconds between tries at reading the policy file


def load_prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text()


def retrieve_policy(state: AgentState, ask: Asker) -> dict:
    """Get every criterion for the requested service.

    Filtered by service, not top-k: a decision has to check every criterion, and a
    ranked cut-off could silently drop an exclusion.
    """
    service = state["case"].requested_service.service
    chunks = [c for c in _read_policy() if c.service == service]
    if not chunks:
        raise StepFailed(f"There are no policy criteria for {service!r}.")
    return {"chunks": chunks}


def _read_policy() -> list[PolicyChunk]:
    """Read the policy file, trying again if the read fails."""
    for wait in (*READ_WAITS, None):
        try:
            return load_chunks()
        except OSError as e:
            if wait is None:
                raise StepFailed(f"The policy file could not be read: {e}") from e
            time.sleep(wait)
        except ValueError as e:
            raise StepFailed(f"The policy file is damaged: {describe(e)}") from e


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


def _open_issues(state: AgentState) -> list[CriticIssue]:
    return state["reviews"][-1].issues


def why_paused(state: AgentState) -> list[str]:
    """Why a person has to decide. Empty means the agent may close the case."""
    if failure := state.get("failure"):
        return [f"A technical problem stopped the agent before it could decide. {failure.reason}"]
    return pause_reasons(state["decision"], _open_issues(state))


def then(next_node: str) -> Callable[[AgentState], str]:
    """Go to next_node, or to a person if the step gave up."""
    return lambda state: "human_review" if state.get("failure") else next_node


def after_critic(state: AgentState) -> str:
    """Revise while the critic objects, up to MAX_REVISIONS times."""
    if state.get("failure"):
        return "human_review"
    revisions = len(state["reviews"]) - 1
    return "revise_criteria" if _open_issues(state) and revisions < MAX_REVISIONS else "judge"


def after_judge(state: AgentState) -> str:
    return "human_review" if why_paused(state) else "finalize"


def finalize(state: AgentState) -> dict:
    decision = state["decision"]
    return {
        "final": FinalDecision(
            case_id=decision.case_id, outcome=decision.outcome, decided_by="agent", note=decision.rationale
        )
    }


def human_review(state: AgentState) -> dict:
    """Pause until a person answers. Resume with Command(resume={"outcome": ..., "note": ...})."""
    case_id = state["request"].case_id
    question = {"case_id": case_id, "reasons": why_paused(state)}
    review = None
    while review is None:
        # LangGraph stores every answer, so raising on a bad one would block the case for good. Ask again.
        try:
            review = HumanReview.model_validate(interrupt(question))
        except ValidationError as e:
            question = {**question, "error": str(e)}
    return {
        "final": FinalDecision(
            case_id=case_id, outcome=review.outcome, decided_by="human", note=review.note
        )
    }


def _criteria_input(state: AgentState, **extra) -> str:
    """The case and its criteria as JSON, plus anything else a prompt needs."""
    fields = {"criterion_id", "criterion_type", "section", "threshold", "text"}
    chunks = state["chunks"]
    return json.dumps(
        {
            "case": state["case"].model_dump(mode="json"),
            "criteria": [c.model_dump(include=fields) for c in chunks if c.criterion_type != "definition"],
            "definitions": [c.model_dump(include=fields) for c in chunks if c.criterion_type == "definition"],
            **extra,
        },
        indent=2,
        ensure_ascii=False,
    )


def _dump(models: list) -> list[dict]:
    return [m.model_dump(mode="json") for m in models]


def _known_ids(ids: list[str], chunks: list[PolicyChunk]) -> None:
    unknown = set(ids) - {c.criterion_id for c in chunks if c.criterion_type != "definition"}
    if unknown:
        raise ValueError(f"the LLM returned criteria that are not in the policy: {sorted(unknown)}")


def _by_id(findings: CriteriaFindings, chunks: list[PolicyChunk]) -> dict[str, CriterionFinding]:
    ids = [f.criterion_id for f in findings.findings]
    if len(ids) != len(set(ids)):
        raise ValueError("the LLM returned more than one finding for a criterion")
    _known_ids(ids, chunks)
    return {f.criterion_id: f for f in findings.findings}


def build_graph(llm: StructuredLLM | None, checkpointer: BaseCheckpointSaver | None = None):
    """Build the agent. Pausing needs a checkpointer; without one, runs are kept in memory only.

    llm may be None when the graph is only used to read or resume a paused case.
    """
    rules = load_prompt("criteria_rules")

    def step(node: Callable[[AgentState, Asker], dict]) -> Callable[[AgentState], dict]:
        """Give a node its limits. If it gives up, record why instead of raising."""

        def run(state: AgentState) -> dict:
            ask = Asker(llm, MAX_CALLS - state.get("calls", 0))
            with tracing.observe(node.__name__) as span:
                try:
                    update = node(state, ask)
                except StepFailed as e:
                    update = {"failure": StepFailure(step=node.__name__, reason=str(e))}
                    span.update(level="ERROR", status_message=str(e))
                span.update(output=update, metadata={"calls": ask.calls, "repairs": ask.repairs})
            return {**update, "calls": ask.calls, "repairs": [f"{node.__name__}: {r}" for r in ask.repairs]}

        run.__name__ = node.__name__
        return run

    def extract_facts(state: AgentState, ask: Asker) -> dict:
        request = state["request"]
        facts = ask(load_prompt("extract_facts"), request.model_dump_json(indent=2), ExtractedFacts)
        return {"case": Case(**request.model_dump(), **facts.model_dump())}

    def ask_findings(ask: Asker, prompt: str, user: str, chunks: list[PolicyChunk]) -> dict[str, CriterionFinding]:
        return _by_id(ask(prompt, user, CriteriaFindings, check=lambda answer: _by_id(answer, chunks)), chunks)

    def check_criteria(state: AgentState, ask: Asker) -> dict:
        prompt = load_prompt("check_criteria") + "\n" + rules
        findings = ask_findings(ask, prompt, _criteria_input(state), state["chunks"])
        scored = [c for c in state["chunks"] if c.criterion_type != "definition"]
        criteria = [to_result(c, findings.get(c.criterion_id)) for c in scored]
        return {"criteria": criteria, "first_criteria": criteria}

    def critic(state: AgentState, ask: Asker) -> dict:
        """Ask the LLM for mistakes, and check the quotes in code."""
        criteria, chunks = state["criteria"], state["chunks"]
        user = _criteria_input(state, findings=_dump(criteria))
        review = ask(
            load_prompt("critic") + rules,
            user,
            CriticReview,
            check=lambda answer: _known_ids([i.criterion_id for i in answer.issues], chunks),
        )
        issues = review.issues + quote_issues(criteria, state["request"], chunks)
        return {"reviews": [*state.get("reviews", []), CriticReview(issues=issues)]}

    def revise_criteria(state: AgentState, ask: Asker) -> dict:
        """Let the proposer answer the critic. Findings it doesn't return stay as they are."""
        user = _criteria_input(state, findings=_dump(state["criteria"]), issues=_dump(_open_issues(state)))
        prompt = load_prompt("revise_criteria") + rules
        revised = ask_findings(ask, prompt, user, state["chunks"])
        chunks = {c.criterion_id: c for c in state["chunks"]}
        return {
            "criteria": [
                to_result(chunks[c.criterion_id], revised[c.criterion_id]) if c.criterion_id in revised else c
                for c in state["criteria"]
            ]
        }

    def judge(state: AgentState, ask: Asker) -> dict:
        """The rules pick the outcome; the LLM only says how sure it is."""
        criteria = state["criteria"]
        outcome, rationale = route(criteria)
        user = _criteria_input(
            state,
            findings=_dump(criteria),
            outcome=outcome,
            rationale=rationale,
            open_issues=_dump(_open_issues(state)),
        )
        judgement = ask(load_prompt("judge"), user, Judgement)
        decision = make_decision(state["case"].case_id, criteria, judgement.confidence)
        return {"judgement": judgement, "decision": decision}

    graph = StateGraph(AgentState)
    for node in (extract_facts, retrieve_policy, check_criteria, critic, revise_criteria, judge):
        graph.add_node(node.__name__, step(node))
    for node in (human_review, finalize):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "extract_facts")
    for name, next_node in (
        ("extract_facts", "retrieve_policy"),
        ("retrieve_policy", "check_criteria"),
        ("check_criteria", "critic"),
        ("revise_criteria", "critic"),
    ):
        graph.add_conditional_edges(name, then(next_node), [next_node, "human_review"])
    graph.add_conditional_edges("critic", after_critic, ["revise_criteria", "judge", "human_review"])
    graph.add_conditional_edges("judge", after_judge, ["human_review", "finalize"])
    graph.add_edge("human_review", END)
    graph.add_edge("finalize", END)
    compiled = graph.compile(checkpointer=checkpointer or InMemorySaver(serde=serializer()))
    return compiled.with_config(recursion_limit=MAX_STEPS)


def thread(case_id: str) -> dict:
    """Each case has one saved run. Delete it before running the case again."""
    return {"configurable": {"thread_id": case_id}}
