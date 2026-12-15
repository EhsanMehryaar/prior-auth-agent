"""Run the agent on synthetic cases and compare its decisions with the gold labels.

Run: python -m src.agent.run cpap-001 home_oxygen-011
     python -m src.agent.run --all
"""

import argparse
import json
import sys
from pathlib import Path

from src.agent.graph import build_graph
from src.agent.llm import get_llm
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


def run_cases(graph, case_ids: list[str]) -> tuple[int, int]:
    """Run each case, print one line per case, and return (matches, crashes)."""
    matches = crashes = 0
    for case_id in case_ids:
        try:
            decision = graph.invoke({"request": load_request(case_id)})["decision"]
        except Exception as e:  # keep going: one bad case shouldn't hide the rest
            crashes += 1
            print(f"{case_id:24} CRASHED  {type(e).__name__}: {e}")
            continue
        gold = gold_outcome(case_id)
        matches += decision.outcome == gold
        mark = "ok  " if decision.outcome == gold else "DIFF"
        print(f"{case_id:24} {mark} {decision.outcome:20} gold: {gold:20} {decision.rationale}")
    print(f"\n{len(case_ids) - crashes}/{len(case_ids)} ran without crashing, {matches}/{len(case_ids)} match the gold outcome")
    return matches, crashes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("case_ids", nargs="*")
    parser.add_argument("--all", action="store_true", help="run every case in data/cases/")
    args = parser.parse_args()
    if args.all == bool(args.case_ids):
        parser.error("give one or more case ids, or --all")
    known = all_case_ids()
    unknown = sorted(set(args.case_ids) - set(known))
    if unknown:
        parser.error(f"unknown case ids: {', '.join(unknown)}")
    try:
        llm = get_llm()
    except NotImplementedError as e:
        parser.error(str(e))
    _, crashes = run_cases(build_graph(llm), known if args.all else args.case_ids)
    return 1 if crashes else 0


if __name__ == "__main__":
    sys.exit(main())
