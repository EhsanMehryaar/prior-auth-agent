"""Evaluate the agent on the gold cases.

python -m evals.run_evals --set gold          run and write evals/reports/gold.json and gold.md
python -m evals.run_evals --set gold --check  replay the last run for free and fail if it misses evals/gate.json

Sets: gold (every approved case), dev (the 31 cases the agent was built on), held_out (the rest).

A run asks Claude only for answers that aren't in evals/recordings/ yet, so repeating it costs nothing
until a prompt, a policy, a case or a schema changes. It prints the most it can cost and stops; add --yes to spend it.
--fresh asks everything again. Needs ANTHROPIC_API_KEY in .env.

--check is what CI runs. It needs no key. See evals/recording.py for what it can and cannot tell.
"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from evals.citations import GRADER_MODEL, check_quotes, grade_citations
from evals.metrics import DEV_CASES, FAILURE_MODES, evaluate
from evals.recording import RECORDINGS, NotRecorded, RecordedLLM, Recording
from evals.retrieval import QUERY_SETS
from evals.retrieval import evaluate as evaluate_search
from src.agent import tracing, usage
from src.agent.graph import build_graph
from src.agent.llm import EFFORT, MODEL, StepFailed, get_llm
from src.agent.run import all_case_ids, run_cases

REPORTS = Path(__file__).parent / "reports"
GATE = Path(__file__).parent / "gate.json"

# Dollars per case, rounded up: the agent took $0.088 in Week 6. The grader is an estimate.
AGENT_COST, GRADER_COST = 0.10, 0.05


def case_ids(name: str) -> list[str]:
    keep = {"gold": lambda c: True, "dev": DEV_CASES.__contains__, "held_out": lambda c: c not in DEV_CASES}[name]
    return [c for c in all_case_ids() if keep(c)]


def recall_at_5() -> float:
    """How often policy search puts the right criterion in the top 5, over both query sets. Local and free."""
    from src.retrieval.hybrid import hybrid_search

    found = total = 0
    for path in QUERY_SETS.values():
        result = evaluate_search(hybrid_search, json.loads(path.read_text()), by_service=True)
        found, total = found + result["top5"], total + result["queries"]
    return round(found / total, 4)


def run(ids: list[str], agent, grader) -> list[dict]:
    """Run the cases, then check and grade their citations."""
    results = run_cases(build_graph(agent), ids)

    def cite(result: dict) -> dict:
        try:
            with usage.collect() as calls:
                return {"quotes": check_quotes(result), "grades": grade_citations(grader, result), "grading_cost": usage.total_cost(calls)}
        except (NotRecorded, StepFailed) as e:
            return {"quotes": check_quotes(result), "grades": [], "grading_error": str(e)}

    with ThreadPoolExecutor(4) as pool:
        return [{**r, **c} for r, c in zip(results, pool.map(cite, results), strict=True)]


def missing_answers(results: list[dict]) -> list[str]:
    return [e for r in results for e in (r["error"], r.get("grading_error")) if e and "no recorded answer" in e]


def check_gate(numbers: dict, gate: dict) -> list[str]:
    """What misses its limit. A number that could not be computed counts as a miss."""

    def value(name: str):
        number = numbers[name]
        return number["rate"] if isinstance(number, dict) else number

    misses = []
    for name, limit in gate["min"].items():
        if value(name) is None or value(name) < limit:
            misses.append(f"{name} is {value(name)}, the gate needs at least {limit}")
    for name, limit in gate["max"].items():
        if value(name) is None or value(name) > limit:
            misses.append(f"{name} is {value(name)}, the gate allows at most {limit}")
    return misses


ROWS = {
    "outcome_accuracy": "Outcomes matching gold",
    "outcome_accuracy_before_critic": "Outcomes before the critic",
    "criterion_accuracy": "Criterion statuses matching gold",
    "criterion_accuracy_before_critic": "Criterion statuses before the critic",
    "missing_evidence_to_human": "Missing-evidence cases sent to a person",
    "closed_wrong": "Wrong decisions no person would see",
    "quotes_exact": "Citations word for word in the sources",
    "citations_correct": "Citations that also support the claim (graded by an LLM)",
    "calls_per_case": "Claude calls per case",
    "seconds_per_case": "Seconds of Claude time per case",
    "cost_per_case": "Dollars per case",
}


def _cell(number) -> str:
    if isinstance(number, dict):
        return f"{number['hits']}/{number['total']} ({number['rate']:.1%})" if number["total"] else "-"
    return "-" if number is None else f"{number:.3g}"


def to_markdown(report: dict) -> str:
    metrics = report["metrics"]
    columns = {"All": metrics["overall"], **metrics["groups"]}
    lines = [
        f"# Eval report: {report['set']} set",
        "",
        f"{report['date']}, {report['model']} at {report['effort']} effort, {metrics['overall']['cases']} cases, one run. "
        f"Citations graded by {report['grader']}.",
        "",
        "dev = the cases the agent was built on. held_out = the cases it wasn't.",
        "",
        "| | " + " | ".join(columns) + " |",
        "|---|" + "---|" * len(columns),
        *(f"| {label} | " + " | ".join(_cell(c[name]) for c in columns.values()) + " |" for name, label in ROWS.items()),
        "",
        f"Policy search recall@5: {report['retrieval_recall_at_5']:.1%}",
        "",
        "## Outcomes",
        "",
        "| Gold | Agent |",
        "|---|---|",
        *(f"| {gold} | " + ", ".join(f"{k}: {n}" for k, n in got.items()) + " |" for gold, got in metrics["confusion"].items()),
        "",
        "## Mistakes by kind",
        "",
        "| Kind | Count | Meaning |",
        "|---|---|---|",
        *(f"| {tag} | {n} | {FAILURE_MODES[tag]} |" for tag, n in metrics["failure_modes"].items()),
        "",
        "## Every mistake",
        "",
        *(f"- **{case}** {f['tag']}: {f['detail']}" for case, found in metrics["failures"].items() for f in found),
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--set", default="gold", choices=["gold", "dev", "held_out"])
    parser.add_argument("--check", action="store_true", help="replay only, and compare with evals/gate.json")
    parser.add_argument("--fresh", action="store_true", help="ask Claude everything again")
    parser.add_argument("--yes", action="store_true", help="spend the money")
    parser.add_argument("--model", default=MODEL, help=f"the agent's model (default: {MODEL})")
    args = parser.parse_args(argv)
    if args.check and args.fresh:
        parser.error("--check never calls Claude, so it can't be --fresh")
    ids = case_ids(args.set)
    if not ids:
        parser.error(f"the {args.set} set has no cases yet")

    recording = Recording(RECORDINGS / f"{args.model}.json", fresh=args.fresh)
    agent = grader = None
    if not args.check:
        most = len(ids) * (AGENT_COST + GRADER_COST)
        print(f"{len(ids)} cases: at most about ${most:.2f}, less if answers are already recorded.")
        if not args.yes:
            print("Nothing was run. Add --yes to run it.")
            return 2
        try:
            agent, grader = get_llm(args.model), get_llm(GRADER_MODEL)
        except RuntimeError as e:
            parser.error(str(e))
        tracing.turn_on()
    try:
        results = run(
            ids, RecordedLLM(recording, args.model, agent), RecordedLLM(recording, GRADER_MODEL, grader)
        )
    finally:
        if not args.check:
            recording.save(finished=set())  # keep every paid answer, even after a crash
            tracing.turn_off()

    if args.check and (stale := missing_answers(results)):
        print(f"\nGATE FAILED: {len(stale)} requests have no recorded answer, so the last eval run is out of date.")
        print("\n".join(f"  {s}" for s in stale[:5]))
        print(f"Run: python -m evals.run_evals --set {args.set} --yes, then commit evals/recordings and evals/reports.")
        return 1

    metrics = evaluate(results)
    report = {
        "set": args.set,
        "date": date.today().isoformat(),
        "model": args.model,
        "effort": EFFORT,
        "grader": GRADER_MODEL,
        "retrieval_recall_at_5": recall_at_5(),
        "metrics": metrics,
        "results": results,
    }
    print("\n" + to_markdown(report).split("## Every mistake")[0])
    if not args.check:
        broken = recording.cut_short | {r["case_id"] for r in results if r["error"] or r.get("grading_error")}
        recording.save(finished=set(ids) - broken)
        if broken:
            print(f"No report written: {', '.join(sorted(broken))} did not finish. Run again to continue.")
            return 1
        REPORTS.mkdir(exist_ok=True)
        (REPORTS / f"{args.set}.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        (REPORTS / f"{args.set}.md").write_text(to_markdown(report))
        print(f"Wrote evals/reports/{args.set}.json and .md. {recording.new} new answers from Claude.")

    misses = check_gate({**metrics["overall"], "retrieval_recall_at_5": report["retrieval_recall_at_5"]}, json.loads(GATE.read_text()))
    print("GATE FAILED:\n  " + "\n  ".join(misses) if misses else "GATE PASSED")
    return 1 if misses else 0


if __name__ == "__main__":
    sys.exit(main())
