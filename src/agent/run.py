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

from src.agent.graph import build_graph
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


def run_case(graph, case_id: str) -> dict:
    """Run one case. A crash is recorded, not raised, so one bad case doesn't hide the rest."""
    result = {"case_id": case_id, "gold": gold_outcome(case_id), "outcome": None, "error": None, "decision": None}
    try:
        decision = graph.invoke({"request": load_request(case_id)})["decision"]
    except Exception as e:
        return {**result, "error": f"{type(e).__name__}: {e}"}
    return {**result, "outcome": decision.outcome, "decision": decision.model_dump(mode="json")}


def run_cases(graph, case_ids: list[str], workers: int = 4) -> list[dict]:
    """Run the cases in parallel, printing one line per case in order."""
    results = []
    with ThreadPoolExecutor(workers) as pool:
        for r in pool.map(lambda case_id: run_case(graph, case_id), case_ids):
            results.append(r)
            if r["error"]:
                print(f"{r['case_id']:24} CRASHED  {r['error']}", flush=True)
            else:
                mark = "ok  " if r["outcome"] == r["gold"] else "DIFF"
                print(
                    f"{r['case_id']:24} {mark} {r['outcome']:20} gold: {r['gold']:20} {r['decision']['rationale']}",
                    flush=True,
                )
    return results


def summarize(results: list[dict]) -> dict:
    return {
        "cases": len(results),
        "crashes": sum(r["error"] is not None for r in results),
        "outcome_matches": sum(r["outcome"] == r["gold"] for r in results),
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
    results = run_cases(build_graph(llm), known if args.all else args.case_ids)
    summary = {
        **summarize(results),
        "models": llm.models,
        "effort": EFFORT,
        "input_tokens": llm.input_tokens,
        "output_tokens": llm.output_tokens,
    }
    print("\n" + json.dumps(summary))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"summary": summary, "results": results}, indent=2, ensure_ascii=False) + "\n")
    return 1 if summary["crashes"] else 0


if __name__ == "__main__":
    sys.exit(main())
