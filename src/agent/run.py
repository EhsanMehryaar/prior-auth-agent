"""Run the agent on synthetic cases and compare its decisions with the gold labels.

Run: python -m src.agent.run cpap-001 home_oxygen-011
     python -m src.agent.run --all --out evals/reports/baseline.json

Calls the Claude API, which costs money. Needs ANTHROPIC_API_KEY in .env.
"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from src.agent import tracing, usage
from src.agent.decide import route
from src.agent.graph import build_graph, thread, why_paused
from src.agent.llm import EFFORT, MODEL, get_llm
from src.schemas import PriorAuthRequest

CASES = Path(__file__).resolve().parents[2] / "data" / "cases"


def all_case_ids() -> list[str]:
    return sorted(p.stem for p in CASES.glob("*.json") if not p.name.endswith(".gold.json"))


def load_request(case_id: str) -> PriorAuthRequest:
    """Load only the request form and notes, so the agent has to extract the facts itself."""
    data = json.loads((CASES / f"{case_id}.json").read_text())
    return PriorAuthRequest(**{k: data[k] for k in PriorAuthRequest.model_fields})


def gold_outcome(case_id: str) -> str:
    return json.loads((CASES / f"{case_id}.gold.json").read_text())["outcome"]


def gold_statuses(case_id: str) -> dict[str, str]:
    criteria = json.loads((CASES / f"{case_id}.gold.json").read_text())["criteria"]
    return {c["criterion_id"]: c["status"] for c in criteria}


def run_case(graph, case_id: str) -> dict:
    """Run one case, adding what it took (see usage.py) and tracing it if tracing is on."""
    with tracing.observe("prior-auth case", "agent", metadata={"case_id": case_id}) as trace, usage.collect() as calls:
        result = _run_case(graph, case_id)
        trace.update(
            input=load_request(case_id).model_dump(mode="json"),
            output={k: result.get(k) for k in ("outcome", "paused", "pause_reasons", "failure", "error")},
        )
        trace.score_trace(
            name="outcome_matches_gold", value=float(result["outcome"] == result["gold"]), data_type="BOOLEAN"
        )
    return {
        **result,
        "input_tokens": sum(c.input_tokens for c in calls),
        "output_tokens": sum(c.output_tokens for c in calls),
        "seconds": round(sum(c.seconds for c in calls), 1),  # spent waiting for Claude
        "cost": usage.total_cost(calls),
        "models": sorted({c.model for c in calls}),
        "retries": sum(c.retries for c in calls),
    }


def _run_case(graph, case_id: str) -> dict:
    """Run one case up to its end or its pause. A crash is recorded, not raised, so one bad case doesn't hide the rest.

    outcome is the agent's own decision. paused says whether a person would have to decide.
    failure is a technical reason for pausing without a decision.
    """
    result = {"case_id": case_id, "gold": gold_outcome(case_id), "outcome": None, "error": None, "failure": None, "decision": None}
    try:
        state = graph.invoke({"request": load_request(case_id)}, thread(case_id))
    except Exception as e:
        return {**result, "error": f"{type(e).__name__}: {e}"}
    result |= {"calls": state["calls"], "repairs": state["repairs"]}
    if failure := state.get("failure"):
        return {**result, "failure": failure.model_dump(), "paused": True, "pause_reasons": why_paused(state)}
    decision = state["decision"]
    return {
        **result,
        "outcome": decision.outcome,
        "outcome_before_critic": route(state["first_criteria"])[0],
        "paused": "final" not in state,
        "pause_reasons": why_paused(state),
        "revisions": len(state["reviews"]) - 1,
        "reviews": [r.model_dump(mode="json") for r in state["reviews"]],
        "judgement": state["judgement"].model_dump(mode="json"),
        "first_statuses": {c.criterion_id: c.status for c in state["first_criteria"]},
        "decision": decision.model_dump(mode="json"),
    }


def run_cases(graph, case_ids: list[str], workers: int = 4) -> list[dict]:
    """Run the cases in parallel, printing one line per case in order."""
    results = []
    with ThreadPoolExecutor(workers) as pool:
        for r in pool.map(lambda case_id: run_case(graph, case_id), case_ids):
            results.append(r)
            if r["error"]:
                print(f"{r['case_id']:24} CRASHED  {r['error']}", flush=True)
            elif r["failure"]:
                print(f"{r['case_id']:24} PAUSED   {r['failure']['step']}: {r['failure']['reason']}", flush=True)
            else:
                mark = "ok  " if r["outcome"] == r["gold"] else "DIFF"
                print(
                    f"{r['case_id']:24} {mark} {r['outcome']:20} gold: {r['gold']:20} "
                    f"confidence: {r['decision']['confidence']:.2f}  revisions: {r['revisions']}  "
                    f"{'paused' if r['paused'] else 'closed'}",
                    flush=True,
                )
    return results


def _status_matches(results: list[dict], statuses) -> int:
    """Criterion statuses that match the gold labels, where statuses(result) gives the agent's."""
    return sum(
        statuses(r).get(criterion_id) == status
        for r in results
        for criterion_id, status in gold_statuses(r["case_id"]).items()
    )


def summarize(results: list[dict]) -> dict:
    finished = [r for r in results if r["error"] is None]
    ran = [r for r in finished if r["failure"] is None]
    return {
        "cases": len(results),
        "crashes": len(results) - len(finished),
        "failed_steps": len(finished) - len(ran),  # paused for a technical reason, with no decision
        "outcome_matches": sum(r["outcome"] == r["gold"] for r in ran),
        "outcome_matches_before_critic": sum(r["outcome_before_critic"] == r["gold"] for r in ran),
        "statuses": sum(len(gold_statuses(r["case_id"])) for r in results),
        "status_matches": _status_matches(
            ran, lambda r: {c["criterion_id"]: c["status"] for c in r["decision"]["criteria"]}
        ),
        "status_matches_before_critic": _status_matches(ran, lambda r: r["first_statuses"]),
        "calls": sum(r["calls"] for r in finished),
        "repairs": sum(len(r["repairs"]) for r in finished),
        "revised_cases": sum(r["revisions"] > 0 for r in ran),
        "paused": sum(r["paused"] for r in finished),
        # The two ways pausing can go wrong: closing a wrong decision, or stopping a clear-cut case.
        "closed_wrong": sum(not r["paused"] and r["outcome"] != r["gold"] for r in ran),
        "paused_without_need": sum(r["paused"] and r["gold"] != "needs_human_review" for r in ran),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("case_ids", nargs="*")
    parser.add_argument("--all", action="store_true", help="run every case in data/cases/")
    parser.add_argument("--model", default=MODEL, help=f"Claude model id (default: {MODEL})")
    parser.add_argument("--out", type=Path, help="save the summary and every decision as JSON")
    args = parser.parse_args()
    if args.all == bool(args.case_ids):
        parser.error("give one or more case ids, or --all")
    known = all_case_ids()
    unknown = sorted(set(args.case_ids) - set(known))
    if unknown:
        parser.error(f"unknown case ids: {', '.join(unknown)}")
    try:
        llm = get_llm(args.model)
    except RuntimeError as e:
        parser.error(str(e))
    tracing.turn_on()
    results = run_cases(build_graph(llm), known if args.all else args.case_ids)
    tracing.turn_off()
    summary = {
        **summarize(results),
        "models": llm.models,
        "retries": llm.retries,
        "effort": EFFORT,
        "input_tokens": llm.input_tokens,
        "output_tokens": llm.output_tokens,
    }
    print("\n" + json.dumps(summary))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"summary": summary, "results": results}, indent=2, ensure_ascii=False) + "\n")
    return 1 if summary["crashes"] or summary["failed_steps"] else 0


if __name__ == "__main__":
    sys.exit(main())
