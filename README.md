# Observability Practice

A hands-on learning lab for AI-agent observability, in `agent-observability-lab/`:
eight implementation specs (`agent-observability-lab/impl_specs/`), each a
minimal build reproducing one landmark paper's key lesson, all sharing one small
instrumented 3-agent LangGraph app (Planner -> Researcher -> Writer).

## Status

| Spec | Paper | Code | Status |
|---|---|---|---|
| 00 base system | OTel GenAI / OpenInference | `app/` | built |
| 01 G-Eval judge | G-Eval | `evals/geval.py`, `evals/run_geval.py` | built |
| 02 pairwise judge | MT-Bench | `evals/pairwise.py`, `evals/run_pairwise.py` | built |
| 03 pass^k harness | τ-bench | `evals/passk.py`, `evals/state_check.py`, `app/orders.py` | built |
| 04 agent-as-judge | Agent-as-a-Judge | `evals/agent_judge.py` | built |
| 05 failure injection + MAST annotation | MAST | `failures/` | built |
| 06 trace localization | TRAIL | `tracedbg/` | built |
| 07 telemetry anomaly detection | LumiMAS | `telemetry/` | built |
| Re-evaluate judges 01, 02, 04 on injected failures | | `evals/discrimination.py` | next |
| One-command end-to-end loop (lab definition of done) | | | spec-only |

Where each result lives (paths under `agent-observability-lab/`): `evals/README.md` (dated G-Eval calibration),
`evals/DISCRIMINATION.md` (judges vs labeled failures), `evals/BIAS_REPORT.md`,
`data/passk_report.md`, `evals/JUDGE_COMPARISON.md`, `failures/FINDINGS.md`,
`tracedbg/RESULTS.md`, `telemetry/SHOWDOWN.md`. Build order and the reason judges
wait for Spec 05's positives: `impl_specs/README.md`.

## Data the specs share

- `data/traces/<run_id>.json` is the versioned trace contract:
  `schema/trace-v1.json`, validated on write and read by `app/trace_schema.py`.
- `data/traces/CORPUS.md` describes the 20-run benign corpus. "Benign" means no
  injected failure, not correct: 12/20 runs exceed the 4-search limit and 9/20
  have no usable citation. Both defects are labeled per run in
  `data/run_labels.jsonl`, and any code that trains on the corpus names its subset.
- `data/traces/inject-*.json` plus `data/annotations.jsonl` form the labeled
  failure corpus: 12 planted failures in 15 runs.

## Layout

- `agent-observability-lab/` is the lab.
- `agent-observability-lab/docs/` holds the companion deck and a Langfuse screenshot.
- `agent-observability-lab/scratch/opentel/` is an unrelated OpenTelemetry SDK
  hello-world, kept as groundwork.

## Architecture notes

- Trace backend is self-hosted Langfuse (UI at localhost:3000), not the
  Phoenix/OpenInference stack the specs mention. Use the Langfuse UI equivalents.
  Instrumentation is the Langfuse LangChain callback handler.
- Containers run on podman, not Docker: invoke `podman-compose` (installed
  in the venv) directly. Langfuse's Postgres publishes on host port 5433
  because a native WSL PostgreSQL already owns 5432.
- Judge model (`JUDGE_MODEL`, default `gpt-4o`, temp 0) is separate from
  the app model (`OPENAI_MODEL`, default `gpt-4o-mini`, temp 0.7).

## Running

From `agent-observability-lab/`, with `.venv` created from `requirements.txt`,
`.env` populated from `.env.example` (`OPENAI_API_KEY`), and Langfuse up
(`cd langfuse && ../.venv/bin/podman-compose up -d`, see `SETUP.md`):

```bash
python -m app.run --topic "..." [--run-id <id>] [--n 10]
python -m app.export_traces --run-id <id> | --all

python -m evals.run_geval [--metric groundedness|instruction_adherence]
python -m evals.run_geval --calibrate          # writes evals/calibration/<UTC>/

# offline checks, no API calls
python -m unittest discover tests
python -m evals.test_state_check
python -m app.corpus_labels --check
python -m evals.discrimination
```

The full command list for specs 02–07 is in `CLAUDE.md`, along with the working
agreements (one spec per session, exactly as written).
