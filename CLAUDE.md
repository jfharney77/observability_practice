# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A hands-on learning lab for AI-agent observability, in `agent-observability-lab/`. Eight implementation specs live in `agent-observability-lab/impl_specs/`, each a minimal build reproducing one landmark paper's key lesson. All builds share one tiny instrumented 3-agent LangGraph app (Planner → Researcher → Writer) defined in Spec 00, which is implemented in `app/`.

**The benign corpus already exists**: 20 runs (`corpus-01`…`corpus-20`, same topic, `gpt-4o-mini` @ temp 0.7) plus `demo-1`/`demo-1b`/`demo-2`, with briefs, `runs.jsonl` lines, and trace JSON. Read `data/traces/CORPUS.md` before judging or training on it — it documents the corpus's known defects (12/20 runs exceed the 4-search limit; 9/20 have no usable citation) and which specs each defect matters to. "Benign" means no injected failure, not correct.

## How to work here

- **Implement one spec per session, exactly as written.** Specs are deliberately small; if anything is ambiguous, ask the user rather than guessing. Do not start on another spec.
- **Order matters:** 00 first (foundation), then 01–04 (judging track) and 05–07 (observability track). After 03 the tracks can interleave, but 05 must precede 06 (06 scores against 05's annotations).
- **The trace format is a contract.** `data/traces/<run_id>.json` produced by Spec 00 is consumed by specs 05–07. Never redesign it in a later session.
- Other cross-spec data files: `data/runs.jsonl` (per-run records), `data/scores.jsonl` (Spec 01 judge scores), `data/annotations.jsonl` (Spec 05 MAST annotations, same shape TRAIL uses — Spec 06 depends on it).

## Commands (Specs 00–01, implemented)

All commands run from `agent-observability-lab/` with `.venv` (created via `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`). Requires `.env` (copy `.env.example`, add `OPENAI_API_KEY`) and Langfuse up (`cd langfuse && ../.venv/bin/podman-compose up -d`; keys are auto-provisioned by the override file — see `SETUP.md`).

**Containers run on podman, not Docker** — Docker Desktop's WSL integration is off, and `podman compose` shells out to the Windows docker-compose binary, so always invoke `podman-compose` (installed in `.venv`) directly. Postgres is published on host port **5433**, not 5432, because a native WSL PostgreSQL 16 service already owns 5432.

```bash
python -m app.run --topic "..." [--run-id <id>] [--n 10]   # run the app, appends to data/runs.jsonl
python -m app.export_traces --run-id <id> | --all          # Langfuse → data/traces/<run_id>.json

python -m evals.run_geval [--metric groundedness|instruction_adherence]  # appends to data/scores.jsonl
python -m evals.run_geval --calibrate                      # judge vs evals/calibration.jsonl
```

The judge model is separate from the app model: `JUDGE_MODEL` (default `gpt-4o`, temp 0) vs `OPENAI_MODEL` (default `gpt-4o-mini`, temp 0.7). Adding a metric means adding one sentence to `CRITERIA` in `evals/geval.py` — no new code. Rubrics are auto-generated once and cached in `evals/rubrics/`; `--regenerate-rubric` redoes the auto-CoT step.

`data/scores.jsonl` is append-only and criteria get reworded, so each record carries `criterion_sha` and `temperature`. Groundedness went through three wordings; **`58e390ca` is live** and earlier lines should be ignored. Two lessons worth not relearning, both in `evals/CALIBRATION.md`:

- **Scope a criterion to what the app was actually told to do.** `WRITER_SYSTEM` constrains only *sources*, never forbidding prior knowledge, so "every claim must appear in a snippet" graded the app against a rule it never had.
- **Keep the criterion to one sentence and let auto-CoT derive the rest** — it does, including rules it was never given. Spelling out rubric detail in the criterion means the auto-CoT step just reformats instructions you already wrote.

The judge cannot see the trace (search-limit violations are invisible to it), and it is only reliable at the extremes: `--self-consistency 5` with `JUDGE_TEMPERATURE=1` puts the noise floor at ~0.83, so 1s and 5s are stable across samples while 3s can swing 2–3 points on identical input. Gate downstream decisions on the extremes, and treat any score gap under ~1 as noise.

## Architecture

**Deviation from the specs:** the trace backend is self-hosted **Langfuse** (UI at localhost:3000), not Phoenix/OpenInference. Instrumentation is the Langfuse LangChain `CallbackHandler` passed in the graph config; each run's `run_id` becomes the Langfuse session id. The `data/` file contracts are unchanged. When later specs mention Phoenix, use the Langfuse UI equivalents.

- `app/` — the base LangGraph app (Spec 00): `graph.py` (Planner → Researcher → Writer, sequential; Researcher does its own tool-call loop, max 4 rounds; token usage accumulated in graph state from `usage_metadata`), `tools.py` (mock `web_search` from `data/fixtures/search_snippets.json` + `save_brief`; run_id is set out-of-band via `tools.set_run_id()`), `run.py`, `export_traces.py` (normalized span schema documented in its docstring — that schema is the spec 05–07 contract; Spec 05's `--inject` flags will be added here later).
- `evals/` — specs 01–04. Spec 01 done: `geval.py` (auto-CoT `generate_rubric` + form-filling `score`, strict JSON with one retry), `run_geval.py` (scores every run, pulls the brief from `data/briefs/` and the evidence from the run's `web_search` TOOL spans). Still to come: order-swapped pairwise judge (02), pass^k harness with deterministic SQLite state checks (03), locate/read/ask agent-judge over `evals/requirements.json` (04).

Not yet implemented (`failures/`, `tracedbg/`, `telemetry/` below describe planned layout, not existing code):
- `failures/` — Spec 05: four failure-injection hooks (`drop-handoff`, `role-confusion`, `loop`, `bad-verify`) implemented as wrappers/monkeypatches — keep `app/` code untouched.
- `tracedbg/` — Spec 06: three trace serializers (RAW / COMPACT / HIERARCHICAL), LLM error localization, scoring against Spec 05 annotations.
- `telemetry/` — Spec 07: per-run EPI + semantic feature vectors, anomaly detector trained on benign runs only, LLM triage layer for flagged runs (reuses Spec 06's COMPACT serializer).

## Design principles baked into the specs

- Deterministic checks (file exists, tool called, DB state diff) never use an LLM; LLM `ask()` only where judgment is genuinely needed.
- Tools are mocked/offline (canned search fixtures) so runs are cheap and deterministic; keep them that way.
- The end goal (lab definition of done): one command that runs the app N times, streams traces to Phoenix, flags anomalies with the Spec 07 detector, localizes/categorizes failures per MAST, and appends confirmed failures to a pass^k-scored regression set.
