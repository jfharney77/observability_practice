"""Spec 03 deterministic state checker (τ-bench idea #1).

    python -m evals.state_check --task task-02      # run one task once, verbose

Success is judged purely by deterministic checks — no LLM anywhere in scoring:
1. the final orders table equals the task's expected_rows exactly, and
2. if the task defines must_say, the agent's final reply contains it
   (case-insensitive substring).
"""
import argparse
import json
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from app import orders  # noqa: E402

TASKS_DIR = Path(__file__).parent / "tasks"


def load_task(task_id: str) -> dict:
    return json.loads((TASKS_DIR / f"{task_id}.json").read_text())


def all_task_ids() -> list[str]:
    return sorted(p.stem for p in TASKS_DIR.glob("task-*.json"))


def check_state(actual_rows: list[list], expected_rows: list[list]) -> bool:
    """Exact full-table compare, both sides ordered by order_id."""
    norm = lambda rows: [list(r) for r in rows]
    return norm(actual_rows) == norm(expected_rows)


def check_must_say(reply: str, must_say) -> bool:
    if not must_say:
        return True
    return must_say.lower() in (reply or "").lower()


def run_task(task: dict, config=None) -> dict:
    """Reset the DB from the seed, run the agent, diff final state. One record."""
    orders.reset_db(task["seed_rows"])
    start = time.perf_counter()
    if task.get("simulated_user"):
        result = orders.run_order_conversation(
            task["prompt"], task["simulated_user"], config
        )
    else:
        result = orders.run_order_task(task["prompt"], config)
    wall_time_s = round(time.perf_counter() - start, 2)
    final_rows = orders.read_rows()
    db_ok = check_state(final_rows, task["expected_rows"])
    say_ok = check_must_say(result["reply"], task.get("must_say"))
    return {
        "task_id": task["task_id"],
        "passed": db_ok and say_ok,
        "db_ok": db_ok,
        "say_ok": say_ok,
        "wall_time_s": wall_time_s,
        "tokens": result["usage"],
        "tool_calls": result["tool_calls"],
        "reply": result["reply"],
    }


def main():
    p = argparse.ArgumentParser(description="Run one Spec 03 task once and check state.")
    p.add_argument("--task", required=True, help="e.g. task-02")
    args = p.parse_args()

    task = load_task(args.task)
    rec = run_task(task)
    print(f"prompt   : {task['prompt']}")
    print(f"tools    : {json.dumps(rec['tool_calls'])}")
    print(f"reply    : {rec['reply']}")
    print(f"db_ok={rec['db_ok']}  say_ok={rec['say_ok']}  -> "
          f"{'PASS' if rec['passed'] else 'FAIL'}  ({rec['wall_time_s']}s)")
    sys.exit(0 if rec["passed"] else 1)


if __name__ == "__main__":
    main()
