"""Spec 03 pass^k reliability harness (τ-bench idea #2).

    python -m evals.passk [--k 8] [--task task-02] [--no-report]

Runs each task k times with a fresh DB every time, temperature left at the
app's normal 0.7 — the variance IS the experiment. Every run is appended to
data/passk.jsonl (with the agent's tool-call sequence, so pass/fail runs can
be diffed without opening traces) and the summary table is rewritten to
data/passk_report.md.

pass@1 here follows the spec's wording — "any success" across the k runs.
pass^k is the τ-bench estimator: the probability that k runs drawn from the
observed sample ALL pass, comb(c, k) / comb(n, k) for c passes out of n runs.
"""
import argparse
import json
from math import comb
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from langfuse import get_client  # noqa: E402
from langfuse.langchain import CallbackHandler  # noqa: E402

from evals.state_check import all_task_ids, load_task, run_task  # noqa: E402

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RUNS_PATH = DATA_DIR / "passk.jsonl"
REPORT_PATH = DATA_DIR / "passk_report.md"


def pass_hat(n: int, c: int, k: int) -> float:
    """τ-bench pass^k estimator: chance that k of the n observed runs all pass."""
    if c < k:
        return 0.0
    return comb(c, k) / comb(n, k)


def run_all(task_ids: list[str], k: int) -> list[dict]:
    records = []
    with RUNS_PATH.open("a") as out:
        for task_id in task_ids:
            task = load_task(task_id)
            for i in range(1, k + 1):
                run_id = f"passk-{task_id}-r{i}"
                handler = CallbackHandler()
                config = {
                    "callbacks": [handler],
                    "run_name": f"spec03 {run_id}",
                    "metadata": {
                        "langfuse_session_id": run_id,
                        "langfuse_tags": ["spec03", task_id],
                    },
                }
                rec = run_task(task, config) | {"run_id": run_id, "attempt": i}
                out.write(json.dumps(rec) + "\n")
                out.flush()
                records.append(rec)
                mark = "PASS" if rec["passed"] else "FAIL"
                detail = "" if rec["passed"] else f"  (db_ok={rec['db_ok']} say_ok={rec['say_ok']})"
                print(f"[{run_id}] {mark}  {rec['wall_time_s']}s{detail}")
    return records


def analyze(records: list[dict], k: int) -> list[dict]:
    stats = []
    for task_id in sorted({r["task_id"] for r in records}):
        runs = [r for r in records if r["task_id"] == task_id]
        n = len(runs)
        c = sum(1 for r in runs if r["passed"])
        stats.append({
            "task_id": task_id,
            "n": n,
            "c": c,
            "pass_at_1": 1.0 if c > 0 else 0.0,  # spec wording: any success
            "pass_hat": {j: pass_hat(n, c, j) for j in range(1, k + 1)},
            "mean_wall_s": sum(r["wall_time_s"] for r in runs) / n,
            "mean_tokens": sum(r["tokens"].get("total_tokens", 0) for r in runs) / n,
        })
    return stats


def write_report(stats: list[dict], k: int) -> None:
    ks = list(range(1, k + 1))
    header = ("| task | passes | pass@1 (any) | "
              + " | ".join(f"pass^{j}" for j in ks)
              + " | mean s | mean tok |")
    sep = "| --- | --- |" + " --- |" * (len(ks) + 3)
    rows = []
    for s in stats:
        cells = " | ".join(f"{s['pass_hat'][j]:.2f}" for j in ks)
        rows.append(
            f"| {s['task_id']} | {s['c']}/{s['n']} | {s['pass_at_1']:.0f} | "
            f"{cells} | {s['mean_wall_s']:.1f} | {s['mean_tokens']:.0f} |"
        )
    lines = [
        "# Spec 03 — pass^k Reliability Report (τ-bench)",
        "",
        f"Each task run k={k} times, fresh SQLite DB per run, "
        "`gpt-4o-mini` @ temp 0.7. Success = deterministic full-table diff "
        "against expected_rows (+ must_say substring where defined); no LLM in "
        "scoring. Source data: `data/passk.jsonl`. Regenerate with "
        "`python -m evals.passk`.",
        "",
        header,
        sep,
        *rows,
        "",
        "pass^k = comb(c, k) / comb(n, k): the estimated probability that k "
        "independent runs of the task ALL succeed. pass@1 is the spec's 'any "
        "success' definition.",
    ]
    REPORT_PATH.write_text("\n".join(lines) + "\n")
    print(f"\nreport written to {REPORT_PATH}")


def main():
    p = argparse.ArgumentParser(description="Spec 03 pass^k harness")
    p.add_argument("--k", type=int, default=8)
    p.add_argument("--task", default=None, help="run a single task id only")
    p.add_argument("--no-report", action="store_true")
    args = p.parse_args()

    task_ids = [args.task] if args.task else all_task_ids()
    records = run_all(task_ids, args.k)
    stats = analyze(records, args.k)

    for s in stats:
        print(f"{s['task_id']}: {s['c']}/{s['n']} passed, "
              f"pass^1={s['pass_hat'][1]:.2f}, pass^{args.k}={s['pass_hat'][args.k]:.2f}")
    if not args.no_report:
        write_report(stats, args.k)
    get_client().flush()


if __name__ == "__main__":
    main()
