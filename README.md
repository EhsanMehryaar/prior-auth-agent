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

## How it works

```
extract_facts -> retrieve_policy -> check_criteria -> critic -> judge
                                       ^__ revise (max 2) __|
judge -> clear                                       -> closed by the agent
      -> needs review, low confidence, open conflict -> pauses for a person -> closed by the reviewer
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

Week 4: policy search now combines BM25 and semantic search, then reranks the hits with a small local
model, and there is a Streamlit screen for reviewing decisions. Not deployed yet. The agent still runs at
31/31 outcomes ([report](evals/reports/week4_run.json)). Its own policy step takes every criterion for the
service rather than the top search hits, because a cut-off could drop an exclusion.

How often the right criterion is in the top 3 ([report](evals/reports/week4_retrieval.json)), searching within one service:

| Search | 43 Week 1 queries | 28 plain-language queries |
|---|---|---|
| BM25 | 42 | 14 |
| Semantic | 40 | 20 |
| BM25 + semantic | 43 | 21 |
| BM25 + semantic + rerank | 42 | 23 |

The reranker was picked from three by its scores on these same queries, so expect slightly lower numbers on new ones.

Week 5: a critic looks for mistakes and can send findings back twice, a judge scores confidence, and unclear
cases pause in a local SQLite file until a reviewer approves or denies them on the screen. Fixed rules still pick
the outcome; the judge can only send a case to a person. One run per model, 31 cases and 324 criteria:

| Matching gold | Before the critic | After |
|---|---|---|
| Sonnet 5.5, outcomes ([report](evals/reports/week5_sonnet.json)) | 27 | 31 |
| Sonnet 5.5, criterion statuses | 299 | 302 |
| Opus 5.5, outcomes ([report](evals/reports/week5_critic.json)) | 31 | 31 |
| Opus 5.5, criterion statuses | 305 | 305 |

On Sonnet the critic fixed two wrong approvals and two wrong denials. It also moved some single statuses away from
the gold labels without changing an outcome. On Opus the LLM critic raised no issues; the word-for-word quote check
in code caught two policy quotes, which were corrected. In both runs all 10 review cases paused and no clear-cut case
did. Confidence never fell below 0.80, so the low-confidence pause has only been exercised with a simulated score.
The critic follows the same written rules as the first check, and the cases were written alongside those rules, so
these are not held-out figures.

Week 6: the agent recovers from failures, or hands the case to a person.

| What goes wrong | What happens |
|---|---|
| Claude times out, is rate limited or returns a server error | Up to 4 retries, waiting longer each time |
| An answer is malformed, or names a criterion that doesn't exist | Sent back with the error, up to 2 times per step |
| Still failing, or 14 calls used on one case | The case pauses with the reason shown, and the agent makes no decision |
| The process is killed during a live run | The screen offers to continue after the last finished step |
| The API key or the account's credit is the problem | The run stops with the error, since a reviewer can't settle that |

[tests/test_faults.py](tests/test_faults.py) injects these faults under the real client, with Claude faked. With
temporary faults, all 31 cases still reach the gold outcome. With a lasting one, all 31 pause and none is decided.

The full run on Sonnet 5.5, now the default model, still matches all 31 gold outcomes (28 before the critic) and
302 of 324 criterion statuses ([report](evals/reports/week6_sonnet.json)). It needed 0 retries and 0 repairs, so
the recovery paths are proven only by the injected faults.

Week 7 (in progress): an eval harness, a regression gate in CI and optional tracing.

`python -m evals.run_evals` reports outcome and per-criterion accuracy, how often missing evidence reaches a person,
whether each quote is word for word and supports its claim (graded by a second Claude model), policy search recall@5,
calls, time and cost per case, and a tag for every mistake. Each answer from Claude is recorded. CI replays the
recording through the current code with no API key, and fails if a number drops below [evals/gate.json](evals/gate.json)
or if a prompt, policy or case changed without a new run.

First run on all 100 cases, Sonnet 5.5, one run ([report](evals/reports/week7_first_run.md)). The 69 held-out cases were
new to the agent, and nothing was tuned on them first. Claude wrote them and Ehsan approved the labels.

| Matching gold | 31 dev cases | 69 held-out cases |
|---|---|---|
| Outcomes before the critic | 28 | 64 |
| Outcomes after the critic | 31 | 67 |
| Criterion statuses | 306 of 324 | 658 of 707 |
| Citations that support the claim, graded by Opus 5.5 | 201 of 216 | 458 of 494 |

The two misses in that run: home_oxygen-026 got a wrong approval, but the judge gave it 4% confidence, so it paused for a
person. bariatric_surgery-029 was denied while its only possible co-morbidity was still being tested; the label said a
person should decide. Ehsan then changed that label to deny, so the [current report](evals/reports/gold.md) shows 99 of 100
and the gate passes. 67 of 69 remains the held-out figure, since the label changed after the result was known.

With Langfuse keys in `.env`, every run is traced: steps, prompts, answers, tokens and cost.

## Setup

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev
cp .env.example .env   # then fill in your keys
uv run python -m src.retrieval.ingest   # rebuild data/policies/chunks.jsonl
uv run pytest
uv run streamlit run app/main.py --server.address localhost   # reviewer screen; opens on saved results
uv run python -m evals.retrieval          # compare the policy searches (free, local)
uv run python -m evals.run_evals --set gold --check   # replay the last eval run (free)
uv run python -m evals.run_evals --set gold --yes     # run the evals; calls the Claude API
uv run python -m src.agent.run cpap-001   # calls the Claude API; --all runs every case
```

The first search downloads two local models, about 80 MB for embeddings and 87 MB for reranking.
With an API key set, the screen also has a button that runs a case live, which costs about 9 cents.
The agent uses Claude Sonnet 5.5 by default; `--model claude-opus-5-5` on the run script switches to Opus.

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
