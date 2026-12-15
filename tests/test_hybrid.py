"""Hybrid search. The fusion tests need no model; the rest are skipped if the models can't be loaded."""

import json
from pathlib import Path

import pytest

from src.retrieval import vector
from src.retrieval.hybrid import fuse, hybrid_search
from src.retrieval.ingest import load_chunks
from src.retrieval.rerank import _load, relevance_score, rerank

TESTS = Path(__file__).parent
CHUNKS = load_chunks()


@pytest.fixture(scope="module")
def chroma_dir(tmp_path_factory):
    path = tmp_path_factory.mktemp("chroma")
    try:
        _load()
        vector.build_index(chroma_dir=path)
    except Exception as exc:  # model download or ONNX load failed
        pytest.skip(f"search models unavailable: {exc}")
    return path


def test_fuse_rewards_agreement_and_keeps_every_hit():
    a, b, c = CHUNKS[:3]
    assert fuse([a, b], [b, c]) == [b, a, c]
    assert fuse([], [a]) == [a]
    assert fuse([], []) == []


def test_rerank_of_nothing_is_nothing():
    assert rerank("anything", []) == []


def test_filters_and_k(chroma_dir):
    hits = hybrid_search("sleep study", service="cpap", k=4, chroma_dir=chroma_dir)
    assert len(hits) == 4 and {h.service for h in hits} == {"cpap"}
    assert {h.ncd_id for h in hybrid_search("surgery", ncd_id="100.1", chroma_dir=chroma_dir)} == {"100.1"}


def test_finds_the_query_bm25_misses(chroma_dir):
    # A strict xfail for BM25 alone in test_search.py.
    hits = hybrid_search("intragastric balloon for weight loss", service="bariatric_surgery", k=3, chroma_dir=chroma_dir)
    assert "100.1-X3" in [h.criterion_id for h in hits]


def test_rerank_order_does_not_depend_on_the_other_candidates(chroma_dir):
    query, few = "oxygen at home while asleep", CHUNKS[10:14]
    many = rerank(query, CHUNKS, k=len(CHUNKS))
    assert rerank(query, few) == [c for c in many if c in few]
    assert relevance_score(query, few[0].search_text) == relevance_score(query, few[0].search_text)


@pytest.mark.parametrize("name, floor", [("search_queries", 42), ("search_queries_plain", 23)])
def test_top_3_does_not_regress(name, floor, chroma_dir):
    """Floors are the Week 4 results: see evals/reports/week4_retrieval.json."""
    queries = json.loads((TESTS / f"{name}.json").read_text())
    found = sum(
        q["expected"] in [h.criterion_id for h in hybrid_search(q["query"], q["service"], k=3, chroma_dir=chroma_dir)]
        for q in queries
    )
    assert found >= floor


def test_missing_or_stale_index_is_rebuilt(tmp_path, chroma_dir):
    fresh = tmp_path / "chroma"
    assert vector.semantic_search("sleep study", k=2, chroma_dir=fresh)
    vector._collection(fresh).modify(metadata={"chunks_sha256": "stale"})
    vector._collection.cache_clear()
    assert vector.semantic_search("sleep study", k=2, chroma_dir=fresh)
    assert vector._collection(fresh).metadata["chunks_sha256"] == vector._fingerprint()
