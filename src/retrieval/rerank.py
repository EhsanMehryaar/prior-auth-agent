"""Rerank search hits with a small cross-encoder that runs locally.

BM25 and the embedding model score the query and the criterion separately. A cross-encoder
reads the two together, which is slower but more accurate, so it only sees the shortlist.

The model (about 87 MB, Apache 2.0) is downloaded from Hugging Face on first use.
"""

from functools import lru_cache

import numpy as np
import onnxruntime
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

from src.schemas import PolicyChunk

MODEL_REPO = "mixedbread-ai/mxbai-rerank-xsmall-v1"
MODEL_REVISION = "b5c6e9da73abc3711f593f705371cdbe9e0fe422"  # pinned, so results don't change under us
MAX_TOKENS = 512


@lru_cache(maxsize=1)
def _load() -> tuple[Tokenizer, onnxruntime.InferenceSession]:
    tokenizer = Tokenizer.from_file(hf_hub_download(MODEL_REPO, "tokenizer.json", revision=MODEL_REVISION))
    tokenizer.enable_truncation(MAX_TOKENS, strategy="only_second")
    model = hf_hub_download(MODEL_REPO, "onnx/model_quantized.onnx", revision=MODEL_REVISION)
    return tokenizer, onnxruntime.InferenceSession(model, providers=["CPUExecutionProvider"])


def relevance_score(query: str, text: str) -> float:
    """Score one text against the query. Only useful for ordering: unrelated texts don't score reliably low.

    One text at a time on purpose. The model is quantized, so in a batch each score would
    shift a little depending on the other texts.
    """
    tokenizer, session = _load()
    encoded = tokenizer.encode(query, text)
    inputs = {
        "input_ids": np.array([encoded.ids], dtype=np.int64),
        "attention_mask": np.array([encoded.attention_mask], dtype=np.int64),
    }
    return float(session.run(None, inputs)[0][0, 0])


def rerank(query: str, chunks: list[PolicyChunk], k: int = 5) -> list[PolicyChunk]:
    """Return the k chunks most relevant to the query, best first."""
    return sorted(chunks, key=lambda c: relevance_score(query, c.search_text), reverse=True)[:k]
