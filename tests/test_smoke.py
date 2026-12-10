"""Smoke test: the package and Week 1 dependencies import."""


def test_imports():
    import chromadb  # noqa: F401
    import pydantic  # noqa: F401
    import rank_bm25  # noqa: F401

    import src.agent  # noqa: F401
    import src.retrieval  # noqa: F401
    import src.schemas  # noqa: F401
