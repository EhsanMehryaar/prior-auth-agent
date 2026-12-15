"""Where paused runs wait for a reviewer: a local SQLite file, so they survive a restart."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver

from src.schemas import (
    Case,
    CriterionResult,
    CriticReview,
    Decision,
    FinalDecision,
    Judgement,
    PolicyChunk,
    PriorAuthRequest,
    StepFailure,
)

CHECKPOINTS = Path(__file__).resolve().parents[2] / "data" / "checkpoints.sqlite"

# The only classes of ours a checkpoint may load: the ones in AgentState.
STATE_TYPES = (
    Case,
    CriterionResult,
    CriticReview,
    Decision,
    FinalDecision,
    Judgement,
    PolicyChunk,
    PriorAuthRequest,
    StepFailure,
)


def serializer() -> JsonPlusSerializer:
    return JsonPlusSerializer(allowed_msgpack_modules=[(t.__module__, t.__name__) for t in STATE_TYPES])


@contextmanager
def open_checkpoints(path: Path = CHECKPOINTS) -> Iterator[SqliteSaver]:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, check_same_thread=False)) as conn:
        yield SqliteSaver(conn, serde=serializer())
