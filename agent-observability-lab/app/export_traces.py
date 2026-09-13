"""Export a run's spans from Langfuse to data/traces/<run_id>.json.

    python -m app.export_traces --run-id <id>
    python -m app.export_traces --all          # every run in runs.jsonl

THIS FILE FORMAT IS THE CONTRACT FOR SPECS 01, 04-07. It is versioned: the
authoritative definition is schema/trace-v1.json, and export_run validates
against it before writing (app/trace_schema.py). Changing the shape below
means bumping schema_version, not editing this docstring.
{
  "schema_version": 1,
  "run_id": str,
  "trace_id": str,
  "spans": [
    {
      "span_id": str,
      "parent_span_id": str | null,
      "name": str,               # e.g. "planner", "ChatOpenAI", "web_search"
      "kind": str,               # Langfuse type; this app emits CHAIN | GENERATION | TOOL
      "start_time": iso8601,
      "end_time": iso8601,
      "duration_ms": float,
      "model": str | null,       # GENERATION spans only
      "tokens": {"prompt": int, "completion": int, "total": int} | null,
      "input": any,
      "output": any,
      "level": str,              # DEFAULT | WARNING | ERROR
      "status_message": str | null
    }
  ]
}
Spans are sorted by start_time; parent_span_id links give the tree.
"""
import argparse
import json
import sys
import time

from dotenv import load_dotenv

load_dotenv()

from langfuse import get_client  # noqa: E402

from app.trace_schema import CURRENT_VERSION, TRACES_DIR, dump_trace  # noqa: E402
from app.tools import DATA_DIR  # noqa: E402
RUNS_PATH = DATA_DIR / "runs.jsonl"


def _iso(dt):
    return dt.isoformat() if dt is not None else None


def _normalize(obs) -> dict:
    duration_ms = None
    if obs.start_time and obs.end_time:
        duration_ms = round((obs.end_time - obs.start_time).total_seconds() * 1000, 1)
    usage = getattr(obs, "usage", None)
    tokens = None
    if usage and (usage.input or usage.output or usage.total):
        tokens = {
            "prompt": usage.input or 0,
            "completion": usage.output or 0,
            "total": usage.total or 0,
        }
    return {
        "span_id": obs.id,
        "parent_span_id": obs.parent_observation_id,
        "name": obs.name,
        "kind": obs.type,
        "start_time": _iso(obs.start_time),
        "end_time": _iso(obs.end_time),
        "duration_ms": duration_ms,
        "model": getattr(obs, "model", None),
        "tokens": tokens,
        "input": obs.input,
        "output": obs.output,
        "level": getattr(obs, "level", "DEFAULT"),
        "status_message": getattr(obs, "status_message", None),
    }


def fetch_trace_id(client, run_id: str, retries: int = 10, delay: float = 3.0) -> str:
    """Find the trace whose session id is run_id. Ingestion is async, so retry."""
    for attempt in range(retries):
        traces = client.api.trace.list(session_id=run_id)
        if traces.data:
            return traces.data[0].id
        if attempt < retries - 1:
            time.sleep(delay)
    raise LookupError(f"no trace found in Langfuse for session/run '{run_id}'")


def build_trace(run_id: str, trace_id: str, observations) -> dict:
    """Langfuse observations -> the versioned trace dict (no I/O)."""
    observations = sorted(observations, key=lambda o: o.start_time)
    return {
        "schema_version": CURRENT_VERSION,
        "run_id": run_id,
        "trace_id": trace_id,
        "spans": [_normalize(o) for o in observations],
    }


def export_run(client, run_id: str) -> str:
    trace_id = fetch_trace_id(client, run_id)
    trace = client.api.trace.get(trace_id)
    out = build_trace(run_id, trace_id, trace.observations)
    return dump_trace(out, TRACES_DIR / f"{run_id}.json")


def main():
    parser = argparse.ArgumentParser(description="Export Langfuse traces to JSON.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--run-id")
    group.add_argument("--all", action="store_true", help="export every run in runs.jsonl lacking a trace file")
    args = parser.parse_args()

    client = get_client()

    if args.run_id:
        run_ids = [args.run_id]
    else:
        with RUNS_PATH.open() as f:
            run_ids = [json.loads(line)["run_id"] for line in f if line.strip()]
        run_ids = [r for r in run_ids if not (TRACES_DIR / f"{r}.json").exists()]
        if not run_ids:
            print("nothing to export — all runs already have trace files")
            return

    failures = 0
    for run_id in run_ids:
        try:
            path = export_run(client, run_id)
            spans = json.loads((TRACES_DIR / f"{run_id}.json").read_text())["spans"]
            print(f"[{run_id}] {len(spans)} spans -> {path}")
        except LookupError as e:
            failures += 1
            print(f"[{run_id}] FAILED: {e}", file=sys.stderr)
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
