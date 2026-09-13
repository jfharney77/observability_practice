# scratch/

Unrelated groundwork, not part of any spec. Nothing in `app/`, `evals/`,
`failures/`, `tracedbg/` or `telemetry/` imports from here.

- `opentel/` is a minimal OpenTelemetry SDK hello-world: manual nested spans to a
  console exporter, written before the lab settled on Langfuse. Run it with
  `./opentel/run.sh`, which sets up its own venv (or uses `uv`). It was at the repo
  root until 2026-09-13.
