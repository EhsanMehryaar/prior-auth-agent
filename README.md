# Prior-Auth Agent

> **Not for clinical use. Synthetic data only.**
> This is a portfolio and learning project. It does not make real coverage decisions, must not be used for
> patient care or claims, and must never be given real patient data.

An AI agent that reviews prior-authorization requests against public Medicare coverage policies. It answers
**approve**, **deny** or **needs human review**, and backs every criterion with a quote from the policy. When it isn't
sure, it stops and leaves the case to a person.

It covers three services: CPAP for sleep apnea (NCD 240.4), home oxygen (NCD 240.2) and bariatric surgery (NCD 100.1).
An NCD is a National Coverage Determination, Medicare's published rule for when it pays for something.

## Results

100 synthetic cases, one run with Claude Sonnet 5.5 ([full report](evals/reports/week7_first_run.md)). The prompts and
rules were built alongside the first 31 cases. The other 69 were new to the agent, so **67 of 69 is the fair number**.

| Matching the hand-checked answer | 31 development cases | 69 held-out cases | All 100 |
|---|---|---|---|
| Outcome, before the critic | 28 | 64 | 92 |
| **Outcome, after the critic** | **31** | **67** | **98** |
| Status of each criterion | 306 of 324 | 658 of 707 | 964 of 1031 |

- **The critic** is a second pass that looks for mistakes in the first findings. It corrected six outcomes and broke none.
- **Quotes:** all 710 citations were word for word in the sources. A second model judged that 659 of them (93%) also
  support the claim they are attached to.
- **Cost:** about 8 cents and 20 seconds of model time per case.

The two misses:

- `home_oxygen-026` was wrongly approved, but the judge gave it 4% confidence, so it paused for a person.
- `bariatric_surgery-029` was denied while a sleep study was still pending. Its label said a person should decide. On
  review, the label was changed to deny, so the [current report](evals/reports/gold.md) shows 99 of 100. The held-out
  figure stays at 67, because the label changed after the result was known.

Limits to keep in mind: this is a single run on synthetic cases. Claude wrote the held-out cases and a person approved
the labels, and no clinician or coverage expert has reviewed them.

## How it works

```mermaid
flowchart LR
    A[Request and<br/>clinical notes] --> B[Extract facts]
    B --> C[Get every policy<br/>criterion]
    C --> D[Check each<br/>criterion]
    D --> E{Critic:<br/>any mistakes?}
    E -- "yes, at most 2 times" --> F[Revise findings]
    F --> E
    E -- no --> G[Judge: fixed rules decide,<br/>the model scores confidence]
    G -- clear --> H[Closed by the agent]
    G -- "missing evidence, low confidence<br/>or open disagreement" --> I[Paused for a person]
    I --> J[Closed by the reviewer]
```

- **Fixed rules pick the outcome, not the model.** The model judges each criterion. [Plain code](src/agent/decide.py)
  turns those findings into a decision.
- **Missing evidence never causes a denial.** It sends the case to a person.
- **Every criterion is checked.** The agent doesn't rely on search to choose them, since a cut-off could drop an exclusion.
- **Every model answer must fit a schema,** and code checks each quote against its source.

The agent is built with LangGraph, Claude and Pydantic. The reviewer screen is Streamlit. Policy search combines
BM25 and semantic search (Chroma), then reranks the hits with a small local model.

### When something breaks

| What goes wrong | What happens |
|---|---|
| Claude times out, is rate limited or returns a server error | Up to 4 retries, waiting longer each time |
| An answer is malformed or names an unknown criterion | Sent back with the error, up to 2 times per step |
| Still failing, or 14 calls used on one case | The case pauses for a person, with no decision |
| The process is killed during a live run | The screen offers to continue from the last finished step |
| The API key or account credit is the problem | The run stops with the error |

The [fault tests](tests/test_faults.py) inject these failures with a fake model. The 100-case run needed no retries,
so these paths are proven by tests, not by real outages.

### Guarding against regressions

Every model answer from the last eval run is [recorded](evals/recordings). On each pull request, CI replays them through
the current code, with no API key and no cost. It fails if a score drops below the [limits](evals/gate.json), or if a
prompt, policy or case changed without a new run.

## Try it

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/). No API key is needed to browse the saved results:

```bash
uv sync --extra dev
uv run streamlit run app/main.py --server.address localhost
```

Start with `home_oxygen-007`, where the critic stopped a wrong approval, and `home_oxygen-026`, which paused at 4%
confidence. The first policy search downloads two small models, about 170 MB in total.

```bash
uv run pytest                                         # tests
uv run python -m evals.run_evals --set gold --check   # replay the last eval run, free
uv run python -m evals.retrieval                      # compare the policy searches, free
```

To run the agent itself, copy `.env.example` to `.env` and add an Anthropic API key. These commands cost money:

```bash
uv run python -m src.agent.run cpap-001            # one case, about 8 cents
uv run python -m evals.run_evals --set gold --yes  # all 100 cases, about $12 with grading
```

With a key set, the screen can also run a case live, and you can approve or deny the cases that pause. Adding Langfuse
keys is meant to trace every run, but that hasn't been tried against a real Langfuse account yet.

## Layout

```
app/             reviewer screen (Streamlit)
src/agent/       graph, decision rules, prompts
src/retrieval/   policy ingest, search, rerank
src/schemas/     Pydantic models
data/policies/   Medicare policy text, split by criterion
data/cases/      100 synthetic cases with labels
evals/           eval harness, recordings, reports
tests/
```

The week-by-week plan and the decision rules are in [prior_auth_agent_plan.md](prior_auth_agent_plan.md).
