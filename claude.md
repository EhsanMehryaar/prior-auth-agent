# Prior-Auth Agent

LangGraph agent that reviews synthetic prior-authorization requests against
Medicare NCD criteria and returns approve / deny / needs human review, with
a policy citation for every criterion. Roadmap: @docs/PLAN.md

## Commands
- Install: `pip install -e ".[dev]"`
- Ingest policies: `python -m src.retrieval.ingest`
- Run app: `streamlit run app/main.py`
- Tests: `pytest`
- Evals: `python -m evals.run_evals --set gold --check`  (free replay; must pass). If it says out of date, a run
  with `--yes` instead of `--check` calls Claude and costs money: ask Ehsan first. (must not regress vs. last report)

## Layout
- src/agent/      graph.py (nodes + edges), state.py, prompts/
- src/retrieval/  ingest, hybrid search, rerank
- src/schemas/    Pydantic models: Case, Criterion, Decision
- evals/          harness, metrics, reports/
- data/cases/     gold-labeled synthetic cases

## Rules
- Synthetic data only. Never add real patient data.
- Never edit data/cases/*gold* labels without asking me.
- Never loosen the CI eval gate thresholds to make a build pass.
- All LLM outputs go through Pydantic schemas; no free-text parsing.
- Prompts live in src/agent/prompts/, not inline in code.

## Workflow
- Before calling a task done: run pytest and evals, report the numbers.
- Keep changes small; one feature per commit.

## Gotchas
- (add as you find them)
- LangGraph saves steps in the background by default, so a killed process can lose them all.
  Pass `durability="sync"` to `invoke`/`stream` when a run must survive a kill.
- Changing a prompt, policy, case, schema or decided outcome makes the recorded answers in evals/recordings/ out of
  date, so the CI gate fails until evals are run again.
- Only the first 31 gold cases may be used for tuning (DEV_CASES in evals/metrics.py). The other 69 are held out.