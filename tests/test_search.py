"""BM25 search: the expected criterion is in the top 3 for each test query."""

import json
from pathlib import Path

import pytest

from src.retrieval.search import search, tokenize
from src.schemas import PolicyChunk

QUERIES = json.loads((Path(__file__).parent / "search_queries.json").read_text())


@pytest.mark.parametrize("case", QUERIES, ids=[q["query"] for q in QUERIES])
def test_expected_criterion_in_top_3(case):
    ids = [c.criterion_id for c in search(case["query"], service=case["service"], k=3)]
    assert case["expected"] in ids, f"got {ids}"


@pytest.mark.parametrize("case", QUERIES, ids=[q["query"] for q in QUERIES])
def test_expected_criterion_in_top_3_without_service_filter(case):
    ids = [c.criterion_id for c in search(case["query"], k=3)]
    assert case["expected"] in ids, f"got {ids}"


def test_returns_policy_chunks_and_respects_k():
    hits = search("CPAP coverage", k=2)
    assert 0 < len(hits) <= 2
    assert all(isinstance(h, PolicyChunk) for h in hits)


def test_filters():
    assert all(h.ncd_id == "240.4" for h in search("sleep test", ncd_id="240.4"))
    assert all(h.service == "home_oxygen" for h in search("oxygen saturation", service="home_oxygen"))
    assert search("apnea hypopnea index", service="home_oxygen") == []
    assert search("sleep test", ncd_id="100.1") == []


def test_unrelated_query_returns_nothing():
    assert search("knee replacement rehabilitation") == []


def test_tokenize_stems_and_drops_stopwords():
    assert tokenize("Who ordered the studies?") == ["order", "study"]
