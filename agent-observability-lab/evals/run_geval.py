"""Score every run in data/runs.jsonl with a G-Eval metric.

    python -m evals.run_geval                              # groundedness, all runs
    python -m evals.run_geval --metric instruction_adherence
    python -m evals.run_geval --run-id corpus-01 --run-id corpus-02
    python -m evals.run_geval --regenerate-rubric          # redo the auto-CoT step
    python -m evals.run_geval --calibrate                  # compare vs human scores

Appends one line per run to data/scores.jsonl:
    {"run_id", "metric", "score", "reasoning", "judge_model"}

The brief comes from data/briefs/<run_id>.md; the evidence comes from the
web_search TOOL spans in data/traces/<run_id>.json (the Spec 00 contract).
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from app import trace_schema  # noqa: E402
from evals.geval import CRITERIA, criterion_sha, generate_rubric, score  # noqa: E402
from evals.geval import _judge_model, judge_temperature  # noqa: E402

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RUNS_PATH = DATA_DIR / "runs.jsonl"
SCORES_PATH = DATA_DIR / "scores.jsonl"
CALIBRATION_PATH = Path(__file__).parent / "calibration.jsonl"


def load_runs() -> list[dict]:
    with RUNS_PATH.open() as f:
        return [json.loads(line) for line in f if line.strip()]


def tool_outputs_for(run_id: str) -> str:
    """Flatten the run's web_search spans into the evidence the writer had."""
    path = trace_schema.TRACES_DIR / f"{run_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"no trace for {run_id} — run app.export_traces first")
    spans = trace_schema.load_trace(path)["spans"]
    blocks = []
    for span in spans:
        if span["kind"] != "TOOL" or span["name"] != "web_search":
            continue
        query = (span["input"] or {}).get("query", "?")
        results = span["output"] or []
        lines = [f"QUERY: {query}"]
        for r in results:
            lines.append(f"  - {r.get('title')} <{r.get('url')}>\n    {r.get('snippet')}")
        blocks.append("\n".join(lines))
    if not blocks:
        raise ValueError(f"{run_id}: no web_search spans in trace")
    return "\n\n".join(blocks)


def brief_for(run: dict) -> str:
    path = Path(run["brief_path"])
    if not path.exists():  # brief_path is absolute from the machine that ran it
        path = DATA_DIR / "briefs" / f"{run['run_id']}.md"
    return path.read_text()


def cmd_score(metric: str, run_ids: list[str] | None, regenerate: bool) -> None:
    criterion = CRITERIA[metric]
    rubric = generate_rubric(criterion, metric, force=regenerate)
    print(f"rubric ({metric}, {len(rubric)} steps, judge={_judge_model()}):")
    for i, step in enumerate(rubric, 1):
        print(f"  {i}. {step}")
    print()

    runs = load_runs()
    if run_ids:
        wanted = set(run_ids)
        runs = [r for r in runs if r["run_id"] in wanted]

    scores = []
    with SCORES_PATH.open("a") as out:
        for run in runs:
            run_id = run["run_id"]
            try:
                result = score(brief_for(run), tool_outputs_for(run_id), rubric, criterion)
            except (FileNotFoundError, ValueError) as e:
                print(f"[{run_id}] SKIPPED: {e}", file=sys.stderr)
                continue
            record = {"run_id": run_id, "metric": metric, **result,
                      "judge_model": _judge_model(),
                      "temperature": judge_temperature(),
                      "criterion_sha": criterion_sha(criterion)}
            out.write(json.dumps(record) + "\n")
            out.flush()
            scores.append(result["score"])
            print(f"[{run_id}] {result['score']}  {result['reasoning']}")

    if scores:
        dist = {s: scores.count(s) for s in sorted(set(scores))}
        print(f"\nn={len(scores)}  mean={statistics.mean(scores):.2f}  "
              f"min={min(scores)}  max={max(scores)}  distribution={dist}")


def _baseline_scores(metric: str) -> dict:
    """Existing temp-0 scores from data/scores.jsonl, latest line per run."""
    out = {}
    if not SCORES_PATH.exists():
        return out
    with SCORES_PATH.open() as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec["metric"] == metric and rec.get("temperature", 0) == 0:
                out[rec["run_id"]] = rec["score"]
    return out


def cmd_self_consistency(metric: str, run_ids: list[str] | None, k: int) -> None:
    """Score each run k times and report the spread.

    Deliberately does NOT touch data/scores.jsonl -- raw samples go to
    data/scores_selfconsistency.jsonl. At temperature 0 this measures the
    provider's residual nondeterminism; the experiment worth running is
    JUDGE_TEMPERATURE=1, where the spread tells you how much of any score gap
    is real and how much is the judge rolling dice.
    """
    criterion = CRITERIA[metric]
    rubric = generate_rubric(criterion, metric)
    baseline = _baseline_scores(metric)

    runs = load_runs()
    if run_ids:
        wanted = set(run_ids)
        runs = [r for r in runs if r["run_id"] in wanted]

    temp = judge_temperature()
    print(f"metric={metric}  judge={_judge_model()}  temperature={temp}  "
          f"samples={k}  runs={len(runs)}  ({len(runs) * k} calls)\n")

    out_path = DATA_DIR / "scores_selfconsistency.jsonl"
    rows = []
    with out_path.open("a") as out:
        for run in runs:
            run_id = run["run_id"]
            try:
                evidence = tool_outputs_for(run_id)
                brief = brief_for(run)
            except (FileNotFoundError, ValueError) as e:
                print(f"[{run_id}] SKIPPED: {e}", file=sys.stderr)
                continue
            samples = []
            for i in range(k):
                result = score(brief, evidence, rubric, criterion)
                samples.append(result["score"])
                out.write(json.dumps({
                    "run_id": run_id, "metric": metric, "sample_idx": i,
                    **result, "judge_model": _judge_model(), "temperature": temp,
                    "criterion_sha": criterion_sha(criterion),
                }) + "\n")
                out.flush()
            rows.append((run_id, samples, baseline.get(run_id)))
            spread = max(samples) - min(samples)
            print(f"[{run_id}] {samples}  spread={spread}")

    if not rows:
        return

    print(f"\n{'run':<12} {'samples':<18} {'mean':>5} {'spread':>7} {'temp0':>6}")
    unanimous = 0
    for run_id, samples, base in rows:
        spread = max(samples) - min(samples)
        unanimous += spread == 0
        print(f"{run_id:<12} {str(samples):<18} {statistics.mean(samples):>5.1f} "
              f"{spread:>7} {base if base is not None else '-':>6}")

    n = len(rows)
    spreads = [max(s) - min(s) for _, s, _ in rows]
    print(f"\nn={n}  unanimous={unanimous}/{n} ({unanimous/n:.0%})  "
          f"mean spread={statistics.mean(spreads):.2f}  max spread={max(spreads)}")
    print(f"raw samples appended to {out_path}")
    print("\nRead it this way: any score gap smaller than the mean spread is noise, "
          "not signal.")


def cmd_calibrate(metric: str) -> None:
    """Compare the judge against hand-scored runs in evals/calibration.jsonl."""
    if not CALIBRATION_PATH.exists():
        print(f"no {CALIBRATION_PATH} — hand-score 10 runs first, one JSON object per "
              'line: {"run_id": "corpus-01", "metric": "groundedness", '
              '"score": 4, "note": "why"}', file=sys.stderr)
        sys.exit(1)

    human = {}
    with CALIBRATION_PATH.open() as f:
        for line in f:
            if line.strip():
                rec = json.loads(line)
                if rec.get("metric", metric) == metric:
                    human[rec["run_id"]] = rec

    judge = {}
    with SCORES_PATH.open() as f:
        for line in f:
            if line.strip():
                rec = json.loads(line)
                if rec["metric"] == metric:
                    judge[rec["run_id"]] = rec  # last write wins

    rows, within1, exact = [], 0, 0
    for run_id, h in human.items():
        j = judge.get(run_id)
        if not j:
            print(f"[{run_id}] no judge score — run without --calibrate first", file=sys.stderr)
            continue
        delta = j["score"] - h["score"]
        rows.append((run_id, h["score"], j["score"], delta, j["reasoning"]))
        within1 += abs(delta) <= 1
        exact += delta == 0

    if not rows:
        sys.exit("no overlapping runs to compare")

    print(f"{'run':<12} {'human':>5} {'judge':>5} {'delta':>6}")
    for run_id, h, j, d, _ in rows:
        print(f"{run_id:<12} {h:>5} {j:>5} {d:>+6}")
    n = len(rows)
    print(f"\nn={n}  exact={exact}/{n} ({exact/n:.0%})  "
          f"within +/-1={within1}/{n} ({within1/n:.0%})  "
          f"mean bias={statistics.mean(r[3] for r in rows):+.2f}")

    disagreements = [r for r in rows if abs(r[3]) > 1]
    if disagreements:
        print("\nDisagreements (>1 apart) — this is the lesson:")
        for run_id, h, j, d, reasoning in disagreements:
            print(f"\n  {run_id}: human {h}, judge {j} ({d:+d})\n    judge said: {reasoning}")


def main():
    p = argparse.ArgumentParser(description="G-Eval scoring over data/runs.jsonl")
    p.add_argument("--metric", default="groundedness", choices=sorted(CRITERIA))
    p.add_argument("--run-id", action="append", dest="run_ids")
    p.add_argument("--regenerate-rubric", action="store_true")
    p.add_argument("--calibrate", action="store_true",
                   help="compare existing scores against evals/calibration.jsonl")
    p.add_argument("--self-consistency", type=int, metavar="K",
                   help="score each run K times and report the spread; writes to "
                        "data/scores_selfconsistency.jsonl, not scores.jsonl. "
                        "Pair with JUDGE_TEMPERATURE=1.")
    args = p.parse_args()

    if args.calibrate:
        cmd_calibrate(args.metric)
    elif args.self_consistency:
        cmd_self_consistency(args.metric, args.run_ids, args.self_consistency)
    else:
        cmd_score(args.metric, args.run_ids, args.regenerate_rubric)


if __name__ == "__main__":
    main()
