"""Keyword search over policy chunks with BM25 (Week 1).

Hybrid retrieval and reranking replace this in Week 4.

Usage:
    from src.retrieval.search import search
    search("AHI threshold for CPAP", service="cpap", k=3)
"""

import re
from functools import lru_cache
from pathlib import Path

from rank_bm25 import BM25Okapi

from src.retrieval.ingest import OUTPUT, load_chunks
from src.schemas import PolicyChunk

_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
_STOPWORDS = frozenset(
    "a an and are as at be by for from has have if in is it of on or the to that this was were with "
    "what which who whom must may can does do".split()
)


def _stem(token: str) -> str:
    """Light suffix stripping so "ordered" matches "order" and "studies" matches "study"."""
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    for suffix in ("ing", "ed"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[: -len(suffix)]
    if token.endswith("s") and not token.endswith("ss") and len(token) > 3:
        return token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    return [_stem(t) for t in _TOKEN.findall(text.lower()) if t not in _STOPWORDS]


class PolicyIndex:
    """BM25 index over a fixed list of chunks."""

    def __init__(self, chunks: list[PolicyChunk]):
        if not chunks:
            raise ValueError("no chunks to index")
        self.chunks = chunks
        # Index the section and threshold with the text so their keywords count too.
        corpus = [tokenize(" ".join(filter(None, (c.section, c.threshold, c.text)))) for c in chunks]
        self.bm25 = BM25Okapi(corpus)

    def search(
        self, query: str, service: str | None = None, ncd_id: str | None = None, k: int = 5
    ) -> list[PolicyChunk]:
        scores = self.bm25.get_scores(tokenize(query))
        ranked = sorted(range(len(self.chunks)), key=lambda i: scores[i], reverse=True)
        hits = [
            self.chunks[i]
            for i in ranked
            if scores[i] > 0
            and (service is None or self.chunks[i].service == service)
            and (ncd_id is None or self.chunks[i].ncd_id == ncd_id)
        ]
        return hits[:k]


@lru_cache(maxsize=4)
def get_index(path: Path = OUTPUT) -> PolicyIndex:
    return PolicyIndex(load_chunks(path))


def search(query: str, service: str | None = None, k: int = 5, ncd_id: str | None = None) -> list[PolicyChunk]:
    """Return up to k chunks for the query, best first, optionally filtered by service or NCD."""
    return get_index().search(query, service=service, ncd_id=ncd_id, k=k)
