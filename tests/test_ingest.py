"""Policy chunks: complete metadata, verbatim source text, and an up-to-date chunks.jsonl."""

import json
import shutil

import pytest
from pydantic import ValidationError

from src.retrieval.ingest import OUTPUT, POLICY_DIR, build_chunks, load_chunks
from src.schemas import PolicyChunk


@pytest.fixture(scope="module")
def chunks():
    return build_chunks()


def test_chunks_jsonl_is_up_to_date(chunks):
    assert load_chunks(OUTPUT) == chunks, "run `python -m src.retrieval.ingest`"


def test_every_chunk_has_complete_metadata(chunks):
    for chunk in chunks:
        for field in ("ncd_id", "service", "section", "criterion_id", "source_url", "effective_date", "text"):
            assert getattr(chunk, field), f"{chunk.criterion_id} missing {field}"
        assert chunk.criterion_id.startswith(chunk.ncd_id + "-")


def test_criterion_ids_are_unique(chunks):
    ids = [c.criterion_id for c in chunks]
    assert len(ids) == len(set(ids))


def test_cpap_criteria_present(chunks):
    cpap = {c.criterion_id: c for c in chunks if c.ncd_id == "240.4"}
    assert {f"240.4-C{i}" for i in range(1, 9)} | {"240.4-A1", "240.4-X1"} == set(cpap)
    assert "greater than or equal to 15 events per hour" in cpap["240.4-C5"].text
    assert cpap["240.4-X1"].criterion_type == "exclusion"
    assert {c.service for c in cpap.values()} == {"cpap"}


def test_home_oxygen_criteria_present(chunks):
    oxygen = {c.criterion_id: c for c in chunks if c.ncd_id == "240.2"}
    expected = {f"240.2-C{i}" for i in range(1, 10)} | {f"240.2-X{i}" for i in range(1, 5)} | {"240.2-D1", "240.2-D2"}
    assert expected == set(oxygen)
    assert "at or below 55 mm Hg" in oxygen["240.2-C5"].text
    assert "hematocrit greater than 56%" in oxygen["240.2-C8"].text
    assert {c.criterion_type for c in oxygen.values() if c.criterion_id.startswith("240.2-X")} == {"exclusion"}
    assert {c.service for c in oxygen.values()} == {"home_oxygen"}
    assert {i for i, c in oxygen.items() if c.criterion_type == "discretionary"} == {"240.2-D1", "240.2-D2"}


def test_bariatric_criteria_present(chunks):
    bariatric = {c.criterion_id: c for c in chunks if c.ncd_id == "100.1"}
    expected = (
        {f"100.1-A{i}" for i in range(1, 9)}
        | {f"100.1-C{i}" for i in range(1, 4)}
        | {f"100.1-X{i}" for i in range(1, 4)}
        | {f"100.1-D{i}" for i in range(1, 5)}
    )
    assert expected == set(bariatric)
    assert "body-mass index ≥ 35" in bariatric["100.1-C1"].text
    assert "Gastric balloon" in bariatric["100.1-X3"].text
    assert {i for i, c in bariatric.items() if c.criterion_type == "discretionary"} == {"100.1-D1", "100.1-D2", "100.1-D3"}
    assert {c.service for c in bariatric.values()} == {"bariatric_surgery"}
    # The LSG prerequisites are a hard requirement, split out of the discretionary D1.
    assert bariatric["100.1-D4"].criterion_type == "requirement"
    assert "BMI" in bariatric["100.1-D4"].text and "BMI" not in bariatric["100.1-D1"].text


def test_text_not_in_source_is_rejected(tmp_path):
    policy_dir = tmp_path / "policies"
    shutil.copytree(POLICY_DIR, policy_dir)
    criteria_file = policy_dir / "criteria" / "ncd_240.4.json"
    criteria = json.loads(criteria_file.read_text())
    criteria[0]["text"] = "AHI greater than or equal to 10 events per hour."
    criteria_file.write_text(json.dumps(criteria))
    with pytest.raises(ValueError, match="not found verbatim"):
        build_chunks(policy_dir)


def test_schema_rejects_bad_chunks(chunks):
    good = chunks[0].model_dump()
    for bad in ({"criterion_type": "maybe"}, {"criterion_id": "C5"}, {"text": ""}, {"extra": 1}):
        with pytest.raises(ValidationError):
            PolicyChunk(**{**good, **bad})
