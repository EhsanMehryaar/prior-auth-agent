"""Draft cases are well-formed, agree with the decision rules, and stay out of the gold set. Says nothing about
whether the labels are right: that is Ehsan's review."""

import json

import pytest

from src.agent.decide import route
from src.agent.run import CASES, all_case_ids
from src.retrieval.ingest import load_chunks, normalize
from src.schemas import Case, Decision

DRAFTS = CASES / "drafts"
CHUNKS = {c.criterion_id: c for c in load_chunks()}
IDS = sorted(p.name.removesuffix(".draft.json") for p in DRAFTS.glob("*.draft.json"))


@pytest.mark.parametrize("case_id", IDS)
def test_draft_case(case_id):
    case = Case.model_validate_json((DRAFTS / f"{case_id}.json").read_text())
    label = Decision.model_validate(json.loads((DRAFTS / f"{case_id}.draft.json").read_text()), context={"chunks": CHUNKS})
    assert case.case_id == label.case_id == case_id
    service = case.requested_service.service
    assert {r.criterion_id for r in label.criteria} == {
        i for i, c in CHUNKS.items() if c.service == service and c.criterion_type != "definition"
    }
    assert route(label.criteria)[0] == label.outcome
    for r in label.criteria:
        assert normalize(r.policy_quote) in normalize(CHUNKS[r.criterion_id].text), r.criterion_id
        if r.patient_quote:
            assert normalize(r.patient_quote) in normalize(case.notes), r.criterion_id


def test_drafts_are_not_gold():
    assert not set(IDS) & set(all_case_ids())
    assert not list(DRAFTS.glob("*.gold.json"))
