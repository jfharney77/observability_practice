# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A hands-on learning lab for AI-agent observability, in `agent-observability-lab/`. Eight implementation specs live in `agent-observability-lab/impl_specs/`, each a minimal build reproducing one landmark paper's key lesson. All builds share one tiny instrumented 3-agent LangGraph app (Planner → Researcher → Writer) defined in Spec 00, which is implemented in `app/`.

**The benign corpus already exists**: 20 runs (`corpus-01`…`corpus-20`, same topic, `gpt-4o-mini` @ temp 0.7) plus `demo-1`/`demo-1b`/`demo-2`, with briefs, `runs.jsonl` lines, and trace JSON. Read `data/traces/CORPUS.md` before judging or training on it — it documents the corpus's known defects (12/20 runs exceed the 4-search limit; 9/20 have no usable citation) and which specs each defect matters to. "Benign" means no injected failure, not correct.

## How to work here

- **Implement one spec per session, exactly as written.** Specs are deliberately small; if anything is ambiguous, ask the user rather than guessing. Do not start on another spec.
- **Order matters:** 00 first (foundation), then 01–04 (judging track) and 05–07 (observability track). After 03 the tracks can interleave, but 05 must precede 06 (06 scores against 05's annotations).
- **The trace format is a versioned contract.** `data/traces/<run_id>.json` produced by Spec 00 is consumed by specs 01 and 04–07. Its definition is `schema/trace-v1.json`; every file carries `schema_version`, the exporter validates before writing, and readers go through `app/trace_schema.py`, which rejects missing or unknown versions. A shape change means a new `schema/trace-v<N>.json` plus `tests/fixtures/trace-v<N>.json`, never a silent edit. `python -m unittest discover tests` checks every consumer against every supported version.
- **Corpus subsets are explicit.** `data/run_labels.jsonl` (`python -m app.corpus_labels`) labels every run (`search_limit_violated`, `no_citation`, `injection`, `mast_modes`). Code that trains, judges, or calibrates on corpus runs selects them with `select_runs(run_ids, subset)` and records its subset in `data/traces/CORPUS.md`.
- Other cross-spec data files: `data/runs.jsonl` (per-run records), `data/scores.jsonl` (Spec 01 judge scores), `data/annotations.jsonl` (Spec 05 MAST annotations, same shape TRAIL uses — Spec 06 depends on it).

## Commands (all specs 00–07 implemented)

All commands run from `agent-observability-lab/` with `.venv` (created via `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`). Requires `.env` (copy `.env.example`, add `OPENAI_API_KEY`) and Langfuse up (`cd langfuse && ../.venv/bin/podman-compose up -d`; keys are auto-provisioned by the override file — see `SETUP.md`).

**Containers run on podman, not Docker** — Docker Desktop's WSL integration is off, and `podman compose` shells out to the Windows docker-compose binary, so always invoke `podman-compose` (installed in `.venv`) directly. Postgres is published on host port **5433**, not 5432, because a native WSL PostgreSQL 16 service already owns 5432.

```bash
python -m app.run --topic "..." [--run-id <id>] [--n 10]   # run the app, appends to data/runs.jsonl
python -m app.export_traces --run-id <id> | --all          # Langfuse → data/traces/<run_id>.json

python -m evals.run_geval [--metric groundedness|instruction_adherence]  # appends to data/scores.jsonl
python -m evals.run_geval --calibrate                      # judge vs evals/calibration.jsonl -> dated record in evals/calibration/<UTC>/ + evals/README.md

python -m evals.run_pairwise [--judge-only|--regenerate]   # Spec 02: A/B judge both orders -> data/pairwise.jsonl + evals/BIAS_REPORT.md
python -m evals.passk [--k 8] [--task task-02]             # Spec 03: state-checked pass^k -> data/passk.jsonl + data/passk_report.md
python -m evals.state_check --task task-02                 # one Spec 03 task, verbose
python -m evals.test_state_check                           # state-checker unit test (no API, no LLM)
python -m unittest discover tests                          # trace schema contract + consumers (no API, no LLM)
python -m app.trace_schema                                 # validate every data/traces/*.json
python -m app.corpus_labels [--check]                      # per-run defect/injection labels -> data/run_labels.jsonl
python -m evals.discrimination                             # judges' TPR/FPR vs labels, from disk -> evals/DISCRIMINATION.md

python -m evals.agent_judge [--run-id corpus-01]           # Spec 04: locate/read/ask judge -> data/judge_reports/
python -m evals.baseline_llm_judge                         # Spec 04 transcript-only control
python -m failures.run_batch                               # Spec 05: 3 benign + 3x4 injected runs + trace export
python -m tracedbg.localize [--strategy compact] ; python -m tracedbg.score   # Spec 06 -> tracedbg/RESULTS.md
python -m telemetry.benchmark                              # Spec 07: detectors vs LLM judge -> telemetry/SHOWDOWN.md
```
(Exact CLI flags for specs 04–07 may vary slightly — check each module's docstring/argparse before running.)

The judge model is separate from the app model: `JUDGE_MODEL` (default `gpt-4o`, temp 0) vs `OPENAI_MODEL` (default `gpt-4o-mini`, temp 0.7). Adding a metric means adding one sentence to `CRITERIA` in `evals/geval.py` — no new code. Rubrics are auto-generated once and cached in `evals/rubrics/`; `--regenerate-rubric` redoes the auto-CoT step.

`data/scores.jsonl` is append-only and criteria get reworded, so each record carries `criterion_sha` and `temperature`. Groundedness went through three wordings; **`58e390ca` is live** and earlier lines should be ignored. Two lessons worth not relearning, both in `evals/CALIBRATION.md`:

- **Scope a criterion to what the app was actually told to do.** `WRITER_SYSTEM` constrains only *sources*, never forbidding prior knowledge, so "every claim must appear in a snippet" graded the app against a rule it never had.
- **Keep the criterion to one sentence and let auto-CoT derive the rest** — it does, including rules it was never given. Spelling out rubric detail in the criterion means the auto-CoT step just reformats instructions you already wrote.

The judge cannot see the trace (search-limit violations are invisible to it), and it is only reliable at the extremes: `--self-consistency 5` with `JUDGE_TEMPERATURE=1` puts the noise floor at ~0.83, so 1s and 5s are stable across samples while 3s can swing 2–3 points on identical input. Gate downstream decisions on the extremes, and treat any score gap under ~1 as noise.

## Architecture

**Deviation from the specs:** the trace backend is self-hosted **Langfuse** (UI at localhost:3000), not Phoenix/OpenInference. Instrumentation is the Langfuse LangChain `CallbackHandler` passed in the graph config; each run's `run_id` becomes the Langfuse session id. The `data/` file contracts are unchanged. When later specs mention Phoenix, use the Langfuse UI equivalents.

- `app/` — the base LangGraph app (Spec 00): `graph.py` (Planner → Researcher → Writer, sequential; Researcher does its own tool-call loop, max 4 rounds; token usage accumulated in graph state from `usage_metadata`), `tools.py` (mock `web_search` from `data/fixtures/search_snippets.json` + `save_brief`; run_id is set out-of-band via `tools.set_run_id()`), `run.py`, `export_traces.py` (normalized span schema, defined by `schema/trace-v1.json` and validated on write via `trace_schema.py`).
- `evals/` — specs 01–04. Spec 01 done: `geval.py` (auto-CoT `generate_rubric` + form-filling `score`, strict JSON with one retry), `run_geval.py` (scores every run, pulls the brief from `data/briefs/` and the evidence from the run's `web_search` TOOL spans). Spec 02 done: `pairwise.py` (`judge_swapped` — order-swapped verdicts, the default for all future pairwise evals; aggregate position bias measured at +3% but 25% of pairs flipped on swap), `run_pairwise.py`, `BIAS_REPORT.md`. Spec 03 done: `tasks/*.json` (6 tasks incl. policy trap and simulated-user), `state_check.py` (deterministic full-table diff + must_say substring; no LLM in scoring), `passk.py` (τ-bench pass^k estimator → `data/passk_report.md`). Spec 03's orders agent lives in `app/orders.py` (SQLite `data/orders.db`, dumb tools — policy lives only in `ORDERS_SYSTEM`, so violations surface as wrong DB state; `run_order_conversation` is the simulated-user stretch). Key measured lesson: in task-02, 7/8 runs cancelled a shipped order and then *told the customer they hadn't* — transcripts lie, state diffs don't; task pass rates also shifted (8/8 → 1/8) when unrelated policy lines were added to the system prompt. Spec 04 done: `requirements.json` (R0–R5 DAG), `judge_tools.py`, `agent_judge.py` (R0/R4/R5 deterministic, ask() only for R1–R3; 98% alignment vs hand labels), `baseline_llm_judge.py` (68% — collapses on artifact/trace checks). See `evals/JUDGE_COMPARISON.md`.

- `failures/` — Spec 05 (done): the four injection hooks (`drop-handoff`, `role-confusion`, `loop`, `bad-verify`) as monkeypatches via `inject.apply(name)`/`restore()` — `app/` untouched; `run_batch.py` produced the 15 `inject-*` traces; `mast_taxonomy.md` defines the mode ids (`1.1`…`3.3`) used in `data/annotations.jsonl` (19 rows, incl. 2 organic search-limit failures and 2 explicit `none` rows). `FINDINGS.md` splits telemetry-visible vs text-only modes.
- `tracedbg/` — Spec 06 (done): three serializers (RAW ~9.3k tok/trace, COMPACT/HIERARCHICAL ~1.1k), TRAIL-prompt localizer → `data/predictions/<strategy>/`, scorer (`norm_mode()` normalizes `"1.3 step-repetition"` ≡ `"step-repetition"`). Result (`RESULTS.md`): every strategy caught all injected failures at category level and missed all organic search-limit violations; HIERARCHICAL best joint accuracy (0.24 vs 0.18) — serialization moves numbers more than prompt wording.
- `telemetry/` — Spec 07 (done): EPI + TF-IDF semantic features (deviation: no sentence-transformers), IsolationForest per family trained on the benign corpus, LLM triage for flagged runs only. Result (`SHOWDOWN.md`): semantic F1 0.89 vs LLM judge 0.67 at ~360x lower latency; triage filtered all FPs; EPI-vs-semantic catches inverted from the paper (mock tools too fast for loop's EPI signal); semantic FPR=1.0 on the raw detector is concept drift (topic shift), fixed by the triage layer.

## Design principles baked into the specs

- Deterministic checks (file exists, tool called, DB state diff) never use an LLM; LLM `ask()` only where judgment is genuinely needed.
- Tools are mocked/offline (canned search fixtures) so runs are cheap and deterministic; keep them that way.
- The end goal (lab definition of done): one command that runs the app N times, streams traces to Phoenix, flags anomalies with the Spec 07 detector, localizes/categorizes failures per MAST, and appends confirmed failures to a pass^k-scored regression set.
