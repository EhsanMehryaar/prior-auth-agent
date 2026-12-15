"""Reviewer screen: the decision, the evidence for each criterion, and policy search.

Run: streamlit run app/main.py

Opens on saved results, so it needs no API key. With ANTHROPIC_API_KEY set it can also run a case live.
"""

import sys
from pathlib import Path

import streamlit as st

# Streamlit puts only app/ on the path. This finds src/ even where the project itself isn't installed.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from review import (
    answer,
    drivers,
    excused,
    in_display_order,
    is_interrupted,
    is_paused,
    live_runs_available,
    load_run,
    load_saved_run,
    stream_run,
)
from src.agent.graph import why_paused
from src.agent.llm import get_llm
from src.agent.quotes import quote_in_policy, quote_in_record
from src.agent.run import all_case_ids, gold_outcome, load_request
from src.retrieval.hybrid import hybrid_search
from src.retrieval.ingest import load_chunks
from src.schemas import (
    CriterionResult,
    CriticReview,
    Decision,
    HumanReview,
    Judgement,
    PolicyChunk,
    PriorAuthRequest,
)

SERVICES = {"cpap": "CPAP", "home_oxygen": "Home oxygen", "bariatric_surgery": "Bariatric surgery"}
OUTCOMES = {"approve": "Approve", "deny": "Deny", "needs_human_review": "Needs human review"}
BANNERS = {"approve": st.success, "deny": st.error, "needs_human_review": st.warning}
STATUSES = {
    "met": ":green-badge[Met]",
    "not_met": ":red-badge[Not met]",
    "missing_evidence": ":orange-badge[Missing evidence]",
    "not_applicable": ":gray-badge[Not applicable]",
}
RUN_HELP = "Calls the Claude API: about 9 cents and around 30 seconds. Replaces this case's earlier live run."
STEPS = {
    "extract_facts": "Read the facts from the notes",
    "retrieve_policy": "Collected the policy criteria",
    "check_criteria": "Checked each criterion",
    "critic": "Looked for mistakes in the findings",
    "revise_criteria": "Revised the findings the critic questioned",
    "judge": "Applied the decision rules and scored confidence",
    "finalize": "Closed the case",
    "__interrupt__": "Paused for a reviewer",
}


@st.cache_data
def policy() -> dict[str, PolicyChunk]:
    return {c.criterion_id: c for c in load_chunks()}


def policy_source(chunk: PolicyChunk) -> str:
    return f"[NCD {chunk.ncd_id}, {chunk.section}]({chunk.source_url})"


def run_live(request: PriorAuthRequest, resume: bool = False) -> None:
    with st.status("Running the agent...", expanded=True) as status:
        try:
            for step in stream_run(get_llm(), request, resume):
                st.write(STEPS[step])
        except Exception as e:
            status.update(label="Stopped", state="error")
            st.error(f"The run failed, so there is no new decision. {type(e).__name__}: {e}")
            return
        status.update(label="Finished", state="complete", expanded=False)


def show_run(run: dict) -> None:
    """What happened after the agent's decision: closed by the agent, closed by a person, or waiting for one."""
    case_id = run["request"].case_id
    if not is_paused(run):
        final = run["final"]
        who = "a reviewer" if final.decided_by == "human" else "the agent"
        BANNERS[final.outcome](f"**Closed by {who}: {OUTCOMES[final.outcome].lower()}**")
        if final.decided_by == "human":
            st.text(f"Reviewer's note: {final.note}")
        return
    with st.container(border=True):
        st.markdown("**Paused: this case needs your decision**")
        for reason in why_paused(run):
            st.text(reason)
        if "failure" in run:
            st.caption("You can also run the agent again. Any findings below are unfinished, not a decision.")
        with st.form(f"review-{case_id}", border=False):
            note = st.text_input("Why?", placeholder="A short reason, kept with the decision")
            approve, deny, _ = st.columns([1, 1, 3])
            approved = approve.form_submit_button("Approve", type="primary")
            denied = deny.form_submit_button("Deny")
        if approved or denied:
            if not note.strip():
                st.error("Add a short reason first.")
                return
            answer(case_id, HumanReview(outcome="approve" if approved else "deny", note=note.strip()))
            st.rerun()


def show_saved_pause(reasons: list[str]) -> None:
    """Saved cases can't be answered here, so this only says why the agent stopped for a person."""
    with st.container(border=True):
        st.markdown("**Paused: the agent left this case to a person**")
        for reason in reasons:
            st.text(reason)


def show_critic(reviews: list[CriticReview], judgement: Judgement) -> None:
    raised = [(n, i) for n, r in enumerate(reviews, 1) for i in r.issues]
    with st.expander(f"Critic: {len(raised)} issue(s) raised, {len(reviews) - 1} revision(s)"):
        for n, issue in raised:
            st.text(f"Pass {n}, {issue.criterion_id}: {issue.explanation}")
        st.text(f"Judge: {judgement.reason}")


def show_criterion(c: CriterionResult, request: PriorAuthRequest, drove: bool, is_excused: bool) -> None:
    chunk = policy()[c.criterion_id]
    with st.container(border=True):
        st.markdown(f"**{c.criterion_id}** {STATUSES[c.status]} :gray[{c.criterion_type}]")
        if drove:
            st.markdown("**This criterion drove the outcome.**")
        if is_excused:
            st.caption("Doesn't count against the request: another way to qualify is met or still open.")
        st.text(c.reasoning)
        record, source = st.columns(2)
        with record:
            st.caption("Patient record")
            if c.patient_quote:
                st.text(f"“{c.patient_quote}”")
                if not quote_in_record(c.patient_quote, request):
                    st.warning("Not word for word in the record. Check it against the notes.")
            else:
                st.text("Nothing quoted.")
        with source:
            st.caption("Policy")
            st.text(f"“{c.policy_quote}”")
            if not quote_in_policy(c.policy_quote, chunk):
                st.warning("Not word for word in the policy. Check it against the full text.")
            st.markdown(policy_source(chunk))
        with st.expander("Full criterion text"):
            st.text(chunk.text)


def show_decision(decision: Decision, request: PriorAuthRequest, scored: bool) -> None:
    BANNERS[decision.outcome](f"**{OUTCOMES[decision.outcome]}**")
    st.text(decision.rationale)
    if scored:
        st.caption(f"Confidence: {decision.confidence:.0%}")
    counts = {s: sum(c.status == s for c in decision.criteria) for s in STATUSES}
    st.markdown(" ".join(f"{STATUSES[s]} {n}" for s, n in counts.items() if n))
    driving = {c.criterion_id for c in drivers(decision)}
    excused_ids = excused(decision)
    st.subheader("Criteria")
    for c in in_display_order(decision):
        show_criterion(c, request, c.criterion_id in driving, c.criterion_id in excused_ids)


def review_tab() -> None:
    pick_service, pick_case = st.columns(2)
    service = pick_service.selectbox("Service", SERVICES, format_func=SERVICES.get)
    case_ids = [i for i in all_case_ids() if i.rsplit("-", 1)[0] == service]
    case_id = pick_case.selectbox("Case", case_ids)
    request = load_request(case_id)
    requested = request.requested_service

    left, right = st.columns([2, 3], gap="large")
    with left:
        st.subheader("Request")
        st.text(requested.item)
        st.caption(f"Requested {requested.request_date:%d %b %Y}")
        st.text(f"Ordered by: {requested.ordering_practitioner or 'not stated'}")
        st.subheader("Clinical notes")
        st.text(request.notes)

    with right:
        st.subheader("Agent decision")
        if live_runs_available():
            if st.button("Run the agent on this case", help=RUN_HELP):
                run_live(request)
            if is_interrupted(load_run(case_id)):
                st.warning("The last live run stopped partway. Its finished steps are saved.")
                if st.button("Continue that run"):
                    run_live(request, resume=True)
        gold = f"Hand-checked answer: {OUTCOMES[gold_outcome(case_id)].lower()}."
        run = load_run(case_id)
        if "failure" in run:
            st.caption(f"Live run. {gold}")
            show_run(run)
            if run.get("criteria"):
                st.subheader("What the agent had found")
                for c in run["criteria"]:
                    show_criterion(c, request, drove=False, is_excused=False)
            return
        if "decision" in run:
            st.caption(f"Live run. {gold}")
            show_run(run)
            show_critic(run["reviews"], run["judgement"])
            st.subheader("What the agent decided")
            show_decision(run["decision"], request, scored=True)
            return
        saved = load_saved_run().get(case_id)
        if not saved or not saved.decision:
            st.info("No saved result for this case yet.")
            return
        st.caption(f"Saved result from the last full run. {gold}")
        if saved.pause_reasons:
            show_saved_pause(saved.pause_reasons)
        if saved.before_critic and saved.before_critic != saved.decision.outcome:
            before, after = OUTCOMES[saved.before_critic].lower(), OUTCOMES[saved.decision.outcome].lower()
            st.info(f"The critic changed this outcome from {before} to {after}.")
        if saved.judgement:
            show_critic(saved.reviews, saved.judgement)
        st.subheader("What the agent decided")
        show_decision(saved.decision, request, scored=saved.judgement is not None)


def search_tab() -> None:
    query = st.text_input("Search the policies", placeholder="For example: stomach balloon")
    service = st.selectbox("Limit to", [None, *SERVICES], format_func=lambda s: SERVICES[s] if s else "All services")
    if not query.strip():
        return
    with st.spinner("Searching (the first search also loads the models)..."):
        hits = hybrid_search(query, service=service, k=5)
    st.caption("Closest matches, best first. The search always returns something, even if the policies don't cover it.")
    for chunk in hits:
        with st.container(border=True):
            st.markdown(f"**{chunk.criterion_id}** :gray[{chunk.criterion_type}] {policy_source(chunk)}")
            st.text(chunk.text)


st.set_page_config(page_title="Prior-auth agent", layout="wide")
st.title("Prior-authorization review")
st.caption("Synthetic cases only. A learning project, not for clinical use or real coverage decisions.")
st.caption(
    "Cases to start with: home_oxygen-007 (the critic stopped a wrong approval), "
    "home_oxygen-026 (a wrong approval the judge doubted, so it paused), cpap-001 (a plain approval)."
)
review, find = st.tabs(["Review a case", "Search policies"])
with review:
    review_tab()
with find:
    search_tab()
