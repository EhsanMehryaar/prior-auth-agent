"""Gold cases: every case and gold Decision validates, quotes are verbatim, and the files match the plan table."""

import json
import re
from pathlib import Path

import pytest

from src.retrieval.ingest import load_chunks, normalize
from src.schemas import Case, Decision

CASES = Path(__file__).resolve().parents[1] / "data" / "cases"
CHUNKS = {c.criterion_id: c for c in load_chunks()}
GOLD_FILES = sorted(CASES.glob("*.gold.json"))
CASE_FILES = sorted(p for p in CASES.glob("*.json") if not p.name.endswith(".gold.json"))


def _plan() -> dict[str, dict]:
    rows = {}
    for line in (CASES / "README.md").read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 5 and re.fullmatch(r"[a-z_]+-\d{3}", cells[0]):
            rows[cells[0]] = {"service": cells[1], "outcome": cells[3], "key": [k.strip() for k in cells[4].split(",")]}
    return rows


PLAN = _plan()


def _load(case_id: str) -> tuple[Case, Decision]:
    case = Case.model_validate_json((CASES / f"{case_id}.json").read_text())
    gold = Decision.model_validate(json.loads((CASES / f"{case_id}.gold.json").read_text()), context={"chunks": CHUNKS})
    return case, gold


def test_every_case_has_a_gold_label_and_a_plan_row():
    case_ids = {p.stem for p in CASE_FILES}
    gold_ids = {p.name.removesuffix(".gold.json") for p in GOLD_FILES}
    assert case_ids == gold_ids
    assert case_ids == set(PLAN)


@pytest.mark.parametrize("case_id", sorted(PLAN))
def test_gold_case(case_id):
    case, gold = _load(case_id)
    row = PLAN[case_id]
    assert case.case_id == gold.case_id == case_id
    assert case.requested_service.service == row["service"]
    assert gold.outcome == row["outcome"]

    # Every scored criterion for the service appears, and nothing from another service.
    scored = {cid for cid, c in CHUNKS.items() if c.service == row["service"] and c.criterion_type != "definition"}
    assert {r.criterion_id for r in gold.criteria} == scored

    # The plan's key criteria are the ones that drive the outcome (not met, missing, or CED/discretionary in play).
    by_id = {r.criterion_id: r for r in gold.criteria}
    for cid in row["key"]:
        assert cid in by_id, cid

    notes = normalize(case.notes)
    for r in gold.criteria:
        assert normalize(r.policy_quote) in normalize(CHUNKS[r.criterion_id].text), r.criterion_id
        if r.patient_quote:
            assert normalize(r.patient_quote) in notes, r.criterion_id
