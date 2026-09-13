# Observability Practice

A hands-on learning lab for AI-agent observability. The main project is
`agent-observability-lab/`: eight implementation specs
(`agent-observability-lab/impl_specs/`), each a minimal build reproducing
one landmark paper's key lesson, all sharing a single small instrumented
3-agent LangGraph app (Planner -> Researcher -> Writer). A separate
`opentel/` directory holds a minimal OpenTelemetry SDK hello-world (manual
spans to a console exporter; `./run.sh` sets up its venv and runs it).

## Status — be aware before diving in

Only Specs 00 and 01 are implemented:

- Spec 00 (`app/`) — the base LangGraph app with mocked/offline tools,
  Langfuse tracing, and trace export to a normalized span schema in
  `data/traces/`.
- Spec 01 (`evals/`) — a G-Eval style judge (auto-CoT rubric generation +
  form-filling scorer) with a calibration harness.

Specs 02-04 (pairwise judge, pass^k harness, agent-judge) and 05-07
(failure injection, trace debugging, telemetry/anomaly detection) exist only
as specs; the `failures/`, `tracedbg/`, and `telemetry/` directories
described in the docs do not exist yet. Order matters: 05 must precede 06.

A benign corpus of 20 runs plus demos already exists under `data/traces/`.
Read `data/traces/CORPUS.md` before judging or training on it — "benign"
means no injected failure, not correct (12/20 runs exceed the 4-search
limit; 9/20 have no usable citation).

## Architecture notes

- Trace backend is self-hosted Langfuse (UI at localhost:3000), not the
  Phoenix/OpenInference stack the specs mention — use Langfuse UI
  equivalents. Instrumentation is the Langfuse LangChain callback handler.
- Containers run on podman, not Docker: invoke `podman-compose` (installed
  in the venv) directly. Langfuse's Postgres publishes on host port 5433
  because a native WSL PostgreSQL already owns 5432.
- The trace JSON format and the `data/*.jsonl` files are cross-spec
  contracts; do not redesign them.
- Judge model (`JUDGE_MODEL`, default `gpt-4o`, temp 0) is separate from
  the app model (`OPENAI_MODEL`, default `gpt-4o-mini`, temp 0.7).

## Running (implemented specs)

From `agent-observability-lab/`, with `.venv` created from
`requirements.txt`, `.env` populated (`OPENAI_API_KEY`), and Langfuse up
(`cd langfuse && ../.venv/bin/podman-compose up -d` — see `SETUP.md`):

```bash
python -m app.run --topic "..." [--run-id <id>] [--n 10]
python -m app.export_traces --run-id <id> | --all

python -m evals.run_geval [--metric groundedness|instruction_adherence]
python -m evals.run_geval --calibrate
```

Judge scores append to `data/scores.jsonl`; each record carries
`criterion_sha` because criteria get reworded (for groundedness,
`58e390ca` is the live wording). The judge is only reliable at the score
extremes — treat gaps under about 1 point as noise. Lessons learned live in
`evals/CALIBRATION.md`.

See `agent-observability-lab/README.md` and `SETUP.md` for full details,
and `CLAUDE.md` for the working agreements (one spec per session, exactly
as written).
