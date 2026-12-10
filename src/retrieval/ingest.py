"""Build data/policies/chunks.jsonl from the hand-listed NCD criteria.

Each NCD has an entry in data/policies/sources.json pointing to:
- raw/<file>.md: the policy text copied from the CMS Medicare Coverage Database
- criteria/<file>.json: one hand-written entry per criterion

Every criterion's text must appear verbatim in the raw policy text
(ignoring list markers and whitespace), so a chunk can't drift from its source.

Run: python -m src.retrieval.ingest
"""

import json
import re
from pathlib import Path

from src.schemas import PolicyChunk

POLICY_DIR = Path(__file__).resolve().parents[2] / "data" / "policies"
OUTPUT = POLICY_DIR / "chunks.jsonl"

_LIST_MARKER = re.compile(r"^\s*(?:\d+\.|[a-z]\.|[-*])\s+")


def normalize(text: str) -> str:
    """Drop list markers and collapse whitespace so chunk and source text compare cleanly."""
    lines = (_LIST_MARKER.sub("", line).strip() for line in text.splitlines())
    return re.sub(r"\s+", " ", " ".join(line for line in lines if line)).strip()


def build_chunks(policy_dir: Path = POLICY_DIR) -> list[PolicyChunk]:
    sources = json.loads((policy_dir / "sources.json").read_text())
    chunks: list[PolicyChunk] = []
    for ncd_id, source in sources.items():
        raw = normalize((policy_dir / source["raw_file"]).read_text())
        for item in json.loads((policy_dir / source["criteria_file"]).read_text()):
            if not item["criterion_id"].startswith(f"{ncd_id}-"):
                raise ValueError(f"{item['criterion_id']} does not belong to NCD {ncd_id}")
            if normalize(item["text"]) not in raw:
                raise ValueError(f"{item['criterion_id']}: text not found verbatim in {source['raw_file']}")
            chunks.append(
                PolicyChunk(
                    ncd_id=ncd_id,
                    service=source["service"],
                    source_url=source["source_url"],
                    effective_date=source["effective_date"],
                    **item,
                )
            )
    ids = [c.criterion_id for c in chunks]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"duplicate criterion_id: {duplicates}")
    return chunks


def write_chunks(chunks: list[PolicyChunk], path: Path = OUTPUT) -> None:
    path.write_text("".join(c.model_dump_json() + "\n" for c in chunks))


def load_chunks(path: Path = OUTPUT) -> list[PolicyChunk]:
    return [PolicyChunk.model_validate_json(line) for line in path.read_text().splitlines() if line]


def main() -> None:
    chunks = build_chunks()
    write_chunks(chunks)
    print(f"wrote {len(chunks)} chunks to {OUTPUT.relative_to(POLICY_DIR.parents[1])}")


if __name__ == "__main__":
    main()
