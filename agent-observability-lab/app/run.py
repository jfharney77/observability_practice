"""CLI entry point.

    python -m app.run --topic "..." [--run-id <id>] [--n 10]

Each run: invokes the graph with the Langfuse callback handler (every LLM and
tool call becomes an observation on one trace, tagged with the run_id as the
Langfuse session id), writes the brief via save_brief, and appends a record to
data/runs.jsonl.
"""
import argparse
import json
import time
import uuid

from dotenv import load_dotenv

load_dotenv()

from langfuse import get_client  # noqa: E402
from langfuse.langchain import CallbackHandler  # noqa: E402

from app import tools  # noqa: E402
from app.graph import build_graph  # noqa: E402

RUNS_PATH = tools.DATA_DIR / "runs.jsonl"


def run_once(graph, topic: str, run_id: str) -> dict:
    tools.set_run_id(run_id)
    handler = CallbackHandler()
    start = time.perf_counter()
    result = graph.invoke(
        {"topic": topic, "run_id": run_id, "usage": {}},
        config={
            "callbacks": [handler],
            "run_name": f"spec00 {run_id}",
            "metadata": {
                "langfuse_session_id": run_id,
                "langfuse_tags": ["spec00"],
            },
        },
    )
    wall_time_s = round(time.perf_counter() - start, 2)
    record = {
        "run_id": run_id,
        "topic": topic,
        "final_output": result["brief"],
        "brief_path": result["brief_path"],
        "wall_time_s": wall_time_s,
        "tokens": result["usage"],
    }
    with RUNS_PATH.open("a") as f:
        f.write(json.dumps(record) + "\n")
    return record


def main():
    parser = argparse.ArgumentParser(description="Run the traced 3-agent app.")
    parser.add_argument("--topic", required=True)
    parser.add_argument("--run-id", default=None, help="base run id (default: random)")
    parser.add_argument("--n", type=int, default=1, help="number of runs")
    args = parser.parse_args()

    base_id = args.run_id or f"run-{uuid.uuid4().hex[:8]}"
    graph = build_graph()

    for i in range(args.n):
        run_id = base_id if args.n == 1 else f"{base_id}-{i + 1:02d}"
        record = run_once(graph, args.topic, run_id)
        print(
            f"[{run_id}] {record['wall_time_s']}s, "
            f"{record['tokens'].get('total_tokens', 0)} tokens -> {record['brief_path']}"
        )

    get_client().flush()
    print(f"\n{args.n} run(s) appended to {RUNS_PATH}")
    print("Traces: http://localhost:3000 (project: agent-observability-lab)")


if __name__ == "__main__":
    main()
