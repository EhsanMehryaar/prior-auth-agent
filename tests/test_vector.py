"""Chroma semantic search. Needs the local embedding model (downloaded by Chroma
on first use); skipped if it can't be loaded."""

import json
from pathlib import Path

import pytest

from src.retrieval.search import search
from src.schemas import PolicyChunk

vector = pytest.importorskip("src.retrieval.vector")
QUERIES = json.loads((Path(__file__).parent / "search_queries.json").read_text())


@pytest.fixture(scope="module")
def chroma_dir(tmp_path_factory):
    path = tmp_path_factory.mktemp("chroma")
    try:
        vector.build_index(chroma_dir=path)
    except Exception as exc:  # model download or ONNX load failed
        pytest.skip(f"Chroma index unavailable: {exc}")
    return path


def _ids(query, chroma_dir, **kw):
    return [c.criterion_id for c in vector.semantic_search(query, chroma_dir=chroma_dir, **kw)]


def test_finds_gastric_balloon_by_meaning(chroma_dir):
    # BM25 misses this one (strict xfail in test_search.py): "intragastric" never appears in the policy.
    assert "100.1-X3" in _ids("intragastric balloon for weight loss", chroma_dir, service="bariatric_surgery", k=3)


def test_returns_policy_chunks_and_filters(chroma_dir):
    hits = vector.semantic_search("low oxygen at rest", service="home_oxygen", k=4, chroma_dir=chroma_dir)
    assert len(hits) == 4 and all(isinstance(h, PolicyChunk) and h.service == "home_oxygen" for h in hits)
    assert {h.ncd_id for h in vector.semantic_search("sleep study", ncd_id="240.4", chroma_dir=chroma_dir)} == {"240.4"}
    both = vector.semantic_search("sleep study", service="cpap", ncd_id="240.4", k=2, chroma_dir=chroma_dir)
    assert [h.ncd_id for h in both] == ["240.4", "240.4"]


@pytest.mark.parametrize("case", QUERIES, ids=[q["query"] for q in QUERIES])
def test_bm25_or_semantic_finds_expected_in_top_3(case, chroma_dir):
    """What Week 4 hybrid search should at least match: every query is found by one of the two."""
    found = {c.criterion_id for c in search(case["query"], service=case["service"], k=3)}
    found |= set(_ids(case["query"], chroma_dir, service=case["service"], k=3))
    assert case["expected"] in found
