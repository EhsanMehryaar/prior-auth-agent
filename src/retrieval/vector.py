"""Semantic search over policy chunks with Chroma. One half of hybrid.py.

Chroma's default embedding model (all-MiniLM-L6-v2, run locally with ONNX)
turns each chunk into a vector, so a query can match by meaning rather than
exact words.

Usage:
    semantic_search("intragastric balloon", service="bariatric_surgery")

The index lives in data/chroma/ (git-ignored). It is built on first use and rebuilt when
chunks.jsonl changes. To build it by hand: python -m src.retrieval.vector
"""

import hashlib
from functools import lru_cache
from pathlib import Path

import chromadb

from src.retrieval.ingest import OUTPUT, POLICY_DIR, load_chunks
from src.schemas import PolicyChunk

CHROMA_DIR = POLICY_DIR.parent / "chroma"
COLLECTION = "policy_chunks"


def _fingerprint(chunks_path: Path = OUTPUT) -> str:
    return hashlib.sha256(chunks_path.read_bytes()).hexdigest()


def build_index(chunks_path: Path = OUTPUT, chroma_dir: Path = CHROMA_DIR) -> int:
    """(Re)build the Chroma collection from chunks.jsonl. Returns the number of chunks."""
    chunks = load_chunks(chunks_path)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    if COLLECTION in [c.name for c in client.list_collections()]:
        client.delete_collection(COLLECTION)
    collection = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine", "chunks_sha256": _fingerprint(chunks_path)})
    collection.add(
        ids=[c.criterion_id for c in chunks],
        documents=[c.search_text for c in chunks],
        metadatas=[{"ncd_id": c.ncd_id, "service": c.service, "criterion_type": c.criterion_type} for c in chunks],
    )
    _collection.cache_clear()
    return len(chunks)


@lru_cache(maxsize=4)
def _collection(chroma_dir: Path = CHROMA_DIR):
    """Open the index, building it first if it is missing or chunks.jsonl has changed."""
    client = chromadb.PersistentClient(path=str(chroma_dir))
    if COLLECTION in [c.name for c in client.list_collections()]:
        collection = client.get_collection(COLLECTION)
        if (collection.metadata or {}).get("chunks_sha256") == _fingerprint():
            return collection
    build_index(chroma_dir=chroma_dir)
    return client.get_collection(COLLECTION)


@lru_cache(maxsize=1)
def _chunks_by_id(chunks_path: Path = OUTPUT) -> dict[str, PolicyChunk]:
    return {c.criterion_id: c for c in load_chunks(chunks_path)}


def semantic_search(
    query: str,
    service: str | None = None,
    k: int = 5,
    ncd_id: str | None = None,
    chroma_dir: Path = CHROMA_DIR,
) -> list[PolicyChunk]:
    """Return up to k chunks closest in meaning to the query, best first."""
    filters = [{key: value} for key, value in (("service", service), ("ncd_id", ncd_id)) if value]
    where = filters[0] if len(filters) == 1 else ({"$and": filters} if filters else None)
    result = _collection(chroma_dir).query(query_texts=[query], n_results=k, where=where)
    chunks = _chunks_by_id()
    return [chunks[i] for i in result["ids"][0]]


def main() -> None:
    n = build_index()
    print(f"indexed {n} chunks into {CHROMA_DIR.relative_to(POLICY_DIR.parents[1])}/")


if __name__ == "__main__":
    main()
