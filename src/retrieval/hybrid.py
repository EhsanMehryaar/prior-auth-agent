"""Hybrid policy search: BM25 and semantic search, merged and then reranked.

1. BM25 (search.py) finds exact words; semantic search (vector.py) finds similar meaning.
2. Reciprocal rank fusion merges the two lists using only each hit's position, because
   the two kinds of score can't be compared.
3. A cross-encoder (rerank.py) reorders the merged shortlist.

Usage:
    from src.retrieval.hybrid import hybrid_search
    hybrid_search("stomach balloon", service="bariatric_surgery", k=3)

The agent itself doesn't cut its criteria down to the top hits: see retrieve_policy in
src/agent/graph.py.
"""

from pathlib import Path

from src.retrieval.rerank import rerank
from src.retrieval.search import search
from src.retrieval.vector import CHROMA_DIR, semantic_search
from src.schemas import PolicyChunk

CANDIDATES = 10  # hits taken from each search before merging
RRF_K = 60  # the usual constant; larger means top positions count for less


def fuse(*rankings: list[PolicyChunk]) -> list[PolicyChunk]:
    """Merge ranked lists with reciprocal rank fusion, best first."""
    scores: dict[str, float] = {}
    chunks: dict[str, PolicyChunk] = {}
    for ranking in rankings:
        for position, chunk in enumerate(ranking, start=1):
            chunks[chunk.criterion_id] = chunk
            scores[chunk.criterion_id] = scores.get(chunk.criterion_id, 0.0) + 1 / (RRF_K + position)
    return [chunks[i] for i in sorted(scores, key=scores.__getitem__, reverse=True)]


def fused_search(
    query: str, service: str | None = None, k: int = 5, ncd_id: str | None = None, chroma_dir: Path = CHROMA_DIR
) -> list[PolicyChunk]:
    """BM25 plus semantic search, without reranking."""
    filters = {"service": service, "ncd_id": ncd_id, "k": max(CANDIDATES, k)}
    return fuse(search(query, **filters), semantic_search(query, **filters, chroma_dir=chroma_dir))[:k]


def hybrid_search(
    query: str, service: str | None = None, k: int = 5, ncd_id: str | None = None, chroma_dir: Path = CHROMA_DIR
) -> list[PolicyChunk]:
    """Return the k criteria that best answer the query, best first."""
    shortlist = fused_search(query, service, k=2 * max(CANDIDATES, k), ncd_id=ncd_id, chroma_dir=chroma_dir)
    return rerank(query, shortlist, k)
