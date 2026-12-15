# Prior-Auth Agent

> **Synthetic data only. Not for clinical use.**
> This is a portfolio and learning project. It does not make real coverage
> decisions, must not be used for patient care or claims, and must never be
> given real patient data.

A LangGraph agent that reviews synthetic prior-authorization requests against
public Medicare National Coverage Determination (NCD) criteria and returns
**approve**, **deny** or **needs human review**. Every criterion in a decision
cites the exact policy text it relied on.

## Scope (first version)

| Service | Policy |
|---|---|
| CPAP for obstructive sleep apnea | NCD 240.4 |
| Home oxygen | NCD 240.2 |
| Bariatric surgery for morbid obesity | NCD 100.1 |

## How it works (planned)

```
intake -> extract_facts -> retrieve_policy -> check_criteria -> critic -> judge
                                                   ^______________|  (revise, max 2 loops)
judge -> confident            -> final_decision
      -> low conf / conflict  -> human_review (interrupt) -> final_decision
```

Policies are chunked by criterion (not fixed-size chunks), searched with
BM25 plus vector search, and every LLM output goes through a Pydantic schema.
The full roadmap is in [prior_auth_agent_plan.md](prior_auth_agent_plan.md).

## Status

Week 3 done: the linear graph (extract_facts, retrieve_policy, check_criteria, decide) runs on all
31 synthetic cases with Claude. First baseline: 30/31 outcomes match the gold labels
([report](evals/reports/week3_baseline.json)); 31/31 after fixing the one miss
([report](evals/reports/week3_oxygen_routes.json)). These are single runs on cases the prompts and
rules were written alongside, so they are not held-out accuracy figures. The full eval harness comes in Week 7.

## Setup

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev
cp .env.example .env   # then fill in your keys
uv run python -m src.retrieval.ingest   # rebuild data/policies/chunks.jsonl
uv run python -m src.retrieval.vector   # optional: build the local Chroma index
uv run pytest
uv run python -m src.agent.run cpap-001   # calls the Claude API; --all runs every case
```

The first Chroma build downloads its local embedding model (about 80 MB).

## Layout

```
data/policies/   NCD text, chunked with metadata
data/cases/      synthetic cases with gold labels
src/agent/       graph, state, prompts
src/retrieval/   ingest, search, rerank
src/schemas/     Pydantic models: Case, Criterion, Decision
src/api/         FastAPI backend
app/             Streamlit reviewer UI
evals/           eval harness and reports
tests/
```
