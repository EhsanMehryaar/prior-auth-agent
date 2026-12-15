"""Compare the policy searches: is the expected criterion near the top?

Two query sets, both in tests/:
- search_queries.json: written in Week 1 alongside BM25, so it favours BM25
- search_queries_plain.json: plain-language wording, written in Week 4 before any search ran on it

Run: python -m evals.retrieval
     python -m evals.retrieval --out evals/reports/week4_retrieval.json

Free: everything runs locally.
"""

import argparse
import json
from pathlib import Path

from src.retrieval.hybrid import fused_search, hybrid_search
from src.retrieval.search import search
from src.retrieval.vector import semantic_search

TESTS = Path(__file__).resolve().parents[1] / "tests"
QUERY_SETS = {"week1": TESTS / "search_queries.json", "plain": TESTS / "search_queries_plain.json"}
SEARCHES = {"bm25": search, "semantic": semantic_search, "fused": fused_search, "fused+rerank": hybrid_search}
K = 5


def evaluate(search_fn, queries: list[dict], by_service: bool) -> dict:
    ranks = []
    misses = []
    for q in queries:
        ids = [c.criterion_id for c in search_fn(q["query"], service=q["service"] if by_service else None, k=K)]
        rank = ids.index(q["expected"]) + 1 if q["expected"] in ids else None
        ranks.append(rank)
        if rank is None or rank > 3:
            misses.append({"query": q["query"], "expected": q["expected"], "got": ids[:3]})
    return {
        "queries": len(queries),
        "top1": sum(r == 1 for r in ranks),
        "top3": sum(r is not None and r <= 3 for r in ranks),
        "top5": sum(r is not None for r in ranks),
        "mrr": round(sum(1 / r for r in ranks if r) / len(ranks), 3),
        "not_in_top3": misses,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, help="save the numbers and the misses as JSON")
    args = parser.parse_args()
    report = {}
    for set_name, path in QUERY_SETS.items():
        queries = json.loads(path.read_text())
        for by_service in (True, False):
            scope = "one service" if by_service else "all services"
            print(f"\n{set_name}, {scope} ({len(queries)} queries)\n{'':14}top1 top3 top5   mrr")
            for name, fn in SEARCHES.items():
                r = evaluate(fn, queries, by_service)
                report.setdefault(set_name, {}).setdefault(scope, {})[name] = r
                print(f"{name:14}{r['top1']:4} {r['top3']:4} {r['top5']:4} {r['mrr']:.3f}")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
