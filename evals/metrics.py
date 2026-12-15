"""Score an eval run against the gold labels. Plain counting, no LLM.

A result is what src.agent.run.run_case returns, plus "quotes" and "grades" from evals/citations.py.
"""

from collections import Counter
from collections.abc import Callable, Iterable

from src.agent.run import gold_statuses

# The cases the prompts and rules were written alongside (Weeks 2 to 6). Every other gold case is held out:
# only its score says something about new cases, and only while nobody tunes the agent on it.
DEV_CASES = frozenset(
    [f"cpap-{n:03}" for n in range(1, 11)]
    + [f"home_oxygen-{n:03}" for n in range(1, 12)]
    + [f"bariatric_surgery-{n:03}" for n in range(1, 11)]
)

REVIEW = "needs_human_review"


def statuses(result: dict) -> dict[str, str]:
    return {c["criterion_id"]: c["status"] for c in (result["decision"] or {"criteria": []})["criteria"]}


def outcome_tag(gold: str, outcome: str | None) -> str | None:
    """Name the mistake, worst first in FAILURE_MODES."""
    if outcome == gold:
        return None
    if outcome is None:
        return "no_decision"
    if gold == REVIEW:
        return "denied_instead_of_review" if outcome == "deny" else "approved_instead_of_review"
    if outcome == REVIEW:
        return "needless_review"
    return "wrong_approval" if outcome == "approve" else "wrong_denial"


def status_tag(gold: str, status: str | None) -> str | None:
    if status == gold:
        return None
    if status is None:
        return "criterion_not_judged"
    if "not_applicable" in (gold, status):
        return "applicability"  # judged a criterion that doesn't apply, or the other way round
    if gold == "missing_evidence":
        return "assumed_a_missing_fact"
    if status == "missing_evidence":
        return "missed_the_evidence"
    return "misjudged_met_or_not"


FAILURE_MODES = {
    "wrong_approval": "Approved, gold says deny",
    "wrong_denial": "Denied, gold says approve",
    "approved_instead_of_review": "Approved, gold says a person should decide",
    "denied_instead_of_review": "Denied, gold says a person should decide",
    "needless_review": "Sent to a person, gold has a clear answer",
    "no_decision": "Crashed or gave up",
    "critic_broke_it": "Right before the critic, wrong after",
    "assumed_a_missing_fact": "Criterion judged although the notes don't settle it",
    "missed_the_evidence": "Called missing evidence although the notes settle it",
    "misjudged_met_or_not": "Met and not met mixed up",
    "applicability": "Judged a criterion that doesn't apply, or skipped one that does",
    "criterion_not_judged": "No finding, because the run stopped",
    "quote_not_exact": "Quote not word for word in the source",
    "quote_does_not_support": "The grader says the quote doesn't support the claim",
}


def failures(result: dict) -> list[dict]:
    """Every mistake in one case, as {tag, detail}."""
    found = []
    gold, outcome = result["gold"], result["outcome"]
    if tag := outcome_tag(gold, outcome):
        detail = result["error"] or (result["failure"] or {}).get("reason") or f"gold {gold}, got {outcome}"
        found.append({"tag": tag, "detail": detail})
        if result.get("outcome_before_critic") == gold:
            found.append({"tag": "critic_broke_it", "detail": f"{gold} before the critic, {outcome} after"})
    got = statuses(result)
    for criterion_id, status in gold_statuses(result["case_id"]).items():
        if tag := status_tag(status, got.get(criterion_id)):
            found.append({"tag": tag, "detail": f"{criterion_id}: gold {status}, got {got.get(criterion_id)}"})
    for q in result.get("quotes", []):
        wrong = [side for side in ("patient", "policy") if not q[f"{side}_quote_exact"]]
        if wrong:
            found.append({"tag": "quote_not_exact", "detail": f"{q['criterion_id']}: {' and '.join(wrong)} quote"})
    for g in result.get("grades", []):
        if not (g["patient_quote_supports"] and g["policy_quote_supports"]):
            found.append({"tag": "quote_does_not_support", "detail": f"{g['criterion_id']}: {g['explanation']}"})
    return found


def ratio(hits: int, total: int) -> dict:
    return {"hits": hits, "total": total, "rate": round(hits / total, 4) if total else None}


def _share(results: Iterable[dict], test: Callable[[dict], bool]) -> dict:
    results = list(results)
    return ratio(sum(map(test, results)), len(results))


def _mean(values: Iterable[float | None]) -> float | None:
    values = list(values)
    return round(sum(values) / len(values), 4) if values and None not in values else None


def score(results: list[dict]) -> dict:
    """The numbers for one group of cases."""
    gold = {r["case_id"]: gold_statuses(r["case_id"]) for r in results}
    pairs = [(s, statuses(r).get(c)) for r in results for c, s in gold[r["case_id"]].items()]
    before = [(s, r.get("first_statuses", {}).get(c)) for r in results for c, s in gold[r["case_id"]].items()]
    lacking = [r for r in results if r["gold"] == REVIEW and "missing_evidence" in gold[r["case_id"]].values()]
    quotes = [q for r in results for q in r.get("quotes", [])]
    grades = [g for r in results for g in r.get("grades", [])]
    exact = {(r["case_id"], q["criterion_id"]) for r in results for q in r.get("quotes", []) if q["patient_quote_exact"] and q["policy_quote_exact"]}
    correct = sum(
        g["patient_quote_supports"] and g["policy_quote_supports"] and (r["case_id"], g["criterion_id"]) in exact
        for r in results
        for g in r.get("grades", [])
    )
    return {
        "cases": len(results),
        "outcome_accuracy": _share(results, lambda r: r["outcome"] == r["gold"]),
        "outcome_accuracy_before_critic": _share(results, lambda r: r.get("outcome_before_critic") == r["gold"]),
        "criterion_accuracy": ratio(sum(a == b for a, b in pairs), len(pairs)),
        "criterion_accuracy_before_critic": ratio(sum(a == b for a, b in before), len(before)),
        "missing_evidence_to_human": _share(lacking, lambda r: r["outcome"] == REVIEW),
        "missing_evidence_denied": sum(r["outcome"] == "deny" for r in lacking),
        # Wrong, and no person would have seen it: the most expensive mistake.
        "closed_wrong": sum(r["outcome"] not in (None, r["gold"]) and not r["paused"] for r in results),
        "quotes_exact": ratio(len(exact), len(quotes)),
        "citations_correct": ratio(correct, len(grades)),
        "crashes": sum(r["error"] is not None for r in results),
        "calls_per_case": _mean(r.get("calls") for r in results),
        "revisions_per_case": _mean(r.get("revisions") for r in results),
        "seconds_per_case": _mean(r.get("seconds") for r in results),
        "cost_per_case": _mean(r.get("cost") for r in results),
    }


def confusion(results: list[dict]) -> dict[str, dict[str, int]]:
    """gold outcome -> agent outcome -> number of cases."""
    table: dict[str, Counter] = {}
    for r in results:
        table.setdefault(r["gold"], Counter())[r["outcome"] or "no decision"] += 1
    return {k: dict(v) for k, v in sorted(table.items())}


def evaluate(results: list[dict]) -> dict:
    """Everything: overall, by group, by criterion, and every mistake."""
    groups = {
        "dev": [r for r in results if r["case_id"] in DEV_CASES],
        "held_out": [r for r in results if r["case_id"] not in DEV_CASES],
    }
    for service in ("cpap", "home_oxygen", "bariatric_surgery"):
        groups[service] = [r for r in results if r["case_id"].rsplit("-", 1)[0] == service]
    by_criterion: dict[str, list[bool]] = {}
    for r in results:
        got = statuses(r)
        for criterion_id, status in gold_statuses(r["case_id"]).items():
            by_criterion.setdefault(criterion_id, []).append(got.get(criterion_id) == status)
    mistakes = {r["case_id"]: found for r in results if (found := failures(r))}
    return {
        "overall": score(results),
        "groups": {name: score(rs) for name, rs in groups.items() if rs},
        "confusion": confusion(results),
        "by_criterion": {c: ratio(sum(hits), len(hits)) for c, hits in sorted(by_criterion.items())},
        "failure_modes": dict(Counter(f["tag"] for found in mistakes.values() for f in found).most_common()),
        "failures": mistakes,
    }
