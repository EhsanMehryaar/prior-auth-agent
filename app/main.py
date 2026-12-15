"""Reviewer screen: the decision, the evidence for each criterion, and policy search.

Run: streamlit run app/main.py

Opens on saved results, so it needs no API key. With ANTHROPIC_API_KEY set it can also run a case live.
"""

import streamlit as st

from review import (
    drivers,
    excused,
    in_display_order,
    live_runs_available,
    load_saved_run,
    quote_in_policy,
    quote_in_record,
)
from src.agent.graph import build_graph
from src.agent.llm import get_llm
from src.agent.run import all_case_ids, gold_outcome, load_request
from src.retrieval.hybrid import hybrid_search
from src.retrieval.ingest import load_chunks
from src.schemas import CriterionResult, Decision, PolicyChunk, PriorAuthRequest

SERVICES = {"cpap": "CPAP", "home_oxygen": "Home oxygen", "bariatric_surgery": "Bariatric surgery"}
OUTCOMES = {"approve": "Approve", "deny": "Deny", "needs_human_review": "Needs human review"}
BANNERS = {"approve": st.success, "deny": st.error, "needs_human_review": st.warning}
STATUSES = {
    "met": ":green-badge[Met]",
    "not_met": ":red-badge[Not met]",
    "missing_evidence": ":orange-badge[Missing evidence]",
    "not_applicable": ":gray-badge[Not applicable]",
}
STEPS = {
    "extract_facts": "Read the facts from the notes",
    "retrieve_policy": "Collected the policy criteria",
    "check_criteria": "Checked each criterion",
    "decide": "Applied the decision rules",
}


@st.cache_data
def policy() -> dict[str, PolicyChunk]:
    return {c.criterion_id: c for c in load_chunks()}


def policy_source(chunk: PolicyChunk) -> str:
    return f"[NCD {chunk.ncd_id}, {chunk.section}]({chunk.source_url})"


def run_live(request: PriorAuthRequest) -> Decision:
    with st.status("Running the agent...", expanded=True) as status:
        for update in build_graph(get_llm()).stream({"request": request}, stream_mode="updates"):
            for node, values in update.items():
                st.write(STEPS[node])
                decision = values.get("decision")
        status.update(label="Finished", state="complete", expanded=False)
    return decision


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


def show_decision(decision: Decision, request: PriorAuthRequest) -> None:
    BANNERS[decision.outcome](f"**{OUTCOMES[decision.outcome]}**")
    st.text(decision.rationale)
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
        live = st.session_state.setdefault("live", {})
        if live_runs_available():
            if st.button("Run the agent on this case", help="Calls the Claude API: about 8 cents and 20 to 40 seconds."):
                try:
                    live[case_id] = run_live(request)
                except Exception as e:
                    st.error(f"The run failed, so there is no new decision. {type(e).__name__}: {e}")
        saved = load_saved_run().get(case_id)
        if case_id in live:
            decision, origin = live[case_id], "Live run from this session"
        elif saved and saved.decision:
            decision, origin = saved.decision, "Saved result from the last full run"
        else:
            st.info("No saved result for this case yet.")
            return
        st.caption(f"{origin}. Hand-checked answer: {OUTCOMES[gold_outcome(case_id)].lower()}.")
        show_decision(decision, request)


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
review, find = st.tabs(["Review a case", "Search policies"])
with review:
    review_tab()
with find:
    search_tab()
