"""Spec 05 batch: 3 benign + 3 of each of the 4 injections = 15 traced runs.

    python -m failures.run_batch [--only <injection>] [--export-only]

Reuses app.run.run_once (so runs land in data/runs.jsonl and Langfuse) and
app.export_traces.export_run for the trace files Specs 06-07 consume.
"""
import argparse
import sys
import time

from dotenv import load_dotenv

load_dotenv()

from langfuse import get_client  # noqa: E402

from app.export_traces import export_run  # noqa: E402
from app.graph import build_graph  # noqa: E402
from app.run import run_once  # noqa: E402
from failures import inject  # noqa: E402

TOPIC = "LLM observability with Langfuse tracing"

BATCH = [
    ("benign", "inject-benign"),
    ("drop-handoff", "inject-drop"),
    ("role-confusion", "inject-role"),
    ("loop", "inject-loop"),
    ("bad-verify", "inject-verify"),
]


def batch_run_ids(only=None):
    return [
        (name, f"{prefix}-{i}")
        for name, prefix in BATCH
        if only is None or name == only
        for i in (1, 2, 3)
    ]


def main():
    p = argparse.ArgumentParser(description="Spec 05 injection batch")
    p.add_argument("--only", choices=[b[0] for b in BATCH])
    p.add_argument("--export-only", action="store_true")
    args = p.parse_args()

    runs = batch_run_ids(args.only)

    if not args.export_only:
        for name, run_id in runs:
            inject.apply(name)
            graph = build_graph()  # rebuild so node monkeypatches take effect
            try:
                record = run_once(graph, TOPIC, run_id)
            finally:
                inject.restore()
            print(f"[{run_id}] ({name}) {record['wall_time_s']}s "
                  f"{record['tokens'].get('total_tokens', 0)} tok")
        get_client().flush()
        print("waiting for Langfuse ingestion ...", file=sys.stderr)
        time.sleep(10)

    client = get_client()
    for _, run_id in runs:
        try:
            path = export_run(client, run_id)
            print(f"exported {path}")
        except LookupError as e:
            print(f"[{run_id}] export FAILED: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
