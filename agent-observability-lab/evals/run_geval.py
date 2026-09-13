"""Score every run in data/runs.jsonl with a G-Eval metric.

    python -m evals.run_geval                              # groundedness, all runs
    python -m evals.run_geval --metric instruction_adherence
    python -m evals.run_geval --run-id corpus-01 --run-id corpus-02
    python -m evals.run_geval --regenerate-rubric          # redo the auto-CoT step
    python -m evals.run_geval --calibrate                  # compare vs human scores
                                                           # + write evals/calibration/<UTC>/

Appends one line per run to data/scores.jsonl:
    {"run_id", "metric", "score", "reasoning", "judge_model"}

The brief comes from data/briefs/<run_id>.md; the evidence comes from the
web_search TOOL spans in data/traces/<run_id>.json (the Spec 00 contract).
"""
import argparse
import hashlib
import json
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from app import trace_schema  # noqa: E402
from evals.geval import CRITERIA, criterion_sha, generate_rubric, rubric_path, score  # noqa: E402
from evals.geval import _judge_model, judge_temperature  # noqa: E402

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RUNS_PATH = DATA_DIR / "runs.jsonl"
SCORES_PATH = DATA_DIR / "scores.jsonl"
CALIBRATION_PATH = Path(__file__).parent / "calibration.jsonl"
CALIBRATION_RECORDS_DIR = Path(__file__).parent / "calibration"
CALIBRATION_HISTORY = CALIBRATION_RECORDS_DIR / "history.jsonl"
EVALS_README = Path(__file__).parent / "README.md"
README_BEGIN = "<!-- calibration-history:begin -->"
README_END = "<!-- calibration-history:end -->"
SCALE = (1, 2, 3, 4, 5)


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
    _warn_if_uncalibrated(metric, criterion)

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


def cohen_kappa(a: list[int], b: list[int], weights: str | None = None) -> float | None:
    """Cohen's kappa on the 1-5 scale; weights=None (nominal) or "quadratic"."""
    n = len(a)
    if n == 0:
        return None
    k = len(SCALE)
    idx = {v: i for i, v in enumerate(SCALE)}

    def w(i, j):
        if weights == "quadratic":
            return (i - j) ** 2 / (k - 1) ** 2
        return 0.0 if i == j else 1.0

    observed = sum(w(idx[x], idx[y]) for x, y in zip(a, b)) / n
    pa = [sum(1 for x in a if x == v) / n for v in SCALE]
    pb = [sum(1 for y in b if y == v) / n for v in SCALE]
    expected = sum(w(i, j) * pa[i] * pb[j] for i in range(k) for j in range(k))
    if expected == 0:
        return None  # both raters constant on the same value: kappa undefined
    return 1 - observed / expected


def reliability_curve(rows) -> list[dict]:
    """Per judge score: how many runs got it, and what the human said about them."""
    curve = []
    for s in SCALE:
        humans = [h for _, h, j, _, _ in rows if j == s]
        curve.append({
            "judge_score": s,
            "n": len(humans),
            "mean_human": round(statistics.mean(humans), 2) if humans else None,
            "exact_rate": round(sum(1 for h in humans if h == s) / len(humans), 2)
                          if humans else None,
        })
    return curve


def _labeled_set_sha(human: dict) -> str:
    canon = "\n".join(json.dumps(human[r], sort_keys=True) for r in sorted(human))
    return hashlib.sha256(canon.encode()).hexdigest()


def _git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                             text=True, cwd=Path(__file__).parent, check=True)
        dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True,
                               text=True, cwd=Path(__file__).parent, check=True).stdout
        return out.stdout.strip() + ("-dirty" if dirty.strip() else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def _last_record(metric: str) -> dict | None:
    if not CALIBRATION_HISTORY.exists():
        return None
    last = None
    for line in CALIBRATION_HISTORY.read_text().splitlines():
        if line.strip():
            rec = json.loads(line)
            if rec["metric"] == metric:
                last = rec
    return last


def _warn_if_uncalibrated(metric: str, criterion: str) -> None:
    last = _last_record(metric)
    sha, model = criterion_sha(criterion), _judge_model()
    if last is None:
        print(f"WARNING: no calibration record for {metric} — run --calibrate after scoring\n",
              file=sys.stderr)
    elif (last["criterion_sha"], last["judge_model"]) != (sha, model):
        print(f"WARNING: {metric} last calibrated with criterion {last['criterion_sha']} / "
              f"{last['judge_model']} ({last['utc']}); now {sha} / {model}. "
              "Re-run --calibrate after scoring so the drift is recorded.\n", file=sys.stderr)


def _write_calibration_record(metric: str, criterion: str, human: dict, rows, used: list[dict],
                              stats: dict) -> Path:
    commit = _git_commit()  # before writing anything, or the record marks itself dirty
    now = datetime.now(timezone.utc)
    utc = now.strftime("%Y%m%dT%H%M%SZ")
    out_dir = CALIBRATION_RECORDS_DIR / utc
    out_dir.mkdir(parents=True, exist_ok=False)

    models = sorted({r.get("judge_model") or "?" for r in used})
    temps = sorted({r.get("temperature", 0) for r in used})
    rubric_file = rubric_path(criterion, metric)
    rubric = json.loads(rubric_file.read_text()) if rubric_file.exists() else None
    (out_dir / "rubric.json").write_text(json.dumps(
        rubric or {"metric": metric, "criterion": criterion, "steps": None,
                   "note": f"rubric cache {rubric_file.name} missing"}, indent=2) + "\n")

    record = {
        "utc": now.isoformat(timespec="seconds"),
        "metric": metric,
        "criterion": criterion,
        "criterion_sha": criterion_sha(criterion),
        "judge_model": models[0] if len(models) == 1 else models,
        "judge_temperature": temps[0] if len(temps) == 1 else temps,
        "seed": None,
        "seed_note": "evals/geval.py sends no seed; temperature 0 is the only "
                     "reproducibility control",
        "labeled_set": str(CALIBRATION_PATH.relative_to(Path(__file__).parent.parent)),
        "labeled_set_sha256": _labeled_set_sha(human),
        "labeled_set_n": len(human),
        "scores_source": "data/scores.jsonl (latest line per run for this criterion_sha)",
        "git_commit": commit,
        "command": f"python -m evals.run_geval --metric {metric} --calibrate",
        **stats,
        "reliability_curve": reliability_curve(rows),
        "rows": [{"run_id": r, "human": h, "judge": j, "delta": d} for r, h, j, d, _ in rows],
    }
    (out_dir / "record.json").write_text(json.dumps(record, indent=2) + "\n")

    curve_lines = ["judge_score,n,mean_human,exact_rate"] + [
        f"{c['judge_score']},{c['n']},{'' if c['mean_human'] is None else c['mean_human']},"
        f"{'' if c['exact_rate'] is None else c['exact_rate']}"
        for c in record["reliability_curve"]]
    (out_dir / "reliability_curve.csv").write_text("\n".join(curve_lines) + "\n")

    summary = {k: record[k] for k in (
        "utc", "metric", "criterion_sha", "judge_model", "judge_temperature", "seed",
        "labeled_set_sha256", "n", "exact", "within1", "kappa", "kappa_quadratic",
        "mean_bias", "git_commit", "command")}
    summary["record"] = str(out_dir.relative_to(Path(__file__).parent))
    with CALIBRATION_HISTORY.open("a") as f:
        f.write(json.dumps(summary) + "\n")
    _render_readme_history()
    return out_dir


def _fmt_k(x) -> str:
    return "—" if x is None else f"{x:.2f}"


def _render_readme_history() -> None:
    """Rewrite the generated history table in evals/README.md from history.jsonl."""
    if not EVALS_README.exists():
        return
    text = EVALS_README.read_text()
    if README_BEGIN not in text or README_END not in text:
        return
    recs = [json.loads(l) for l in CALIBRATION_HISTORY.read_text().splitlines() if l.strip()]
    lines = [
        README_BEGIN,
        "| UTC | metric | criterion | judge model | temp | n | exact | ±1 | κ | κ (quadratic) "
        "| bias | labeled set | record |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in recs:
        n = r["n"]
        lines.append(
            f"| {r['utc']} | {r['metric']} | `{r['criterion_sha']}` | {r['judge_model']} "
            f"| {r['judge_temperature']} | {n} | {r['exact']}/{n} | {r['within1']}/{n} "
            f"| {_fmt_k(r['kappa'])} | {_fmt_k(r['kappa_quadratic'])} | {r['mean_bias']:+.2f} "
            f"| `{r['labeled_set_sha256'][:12]}` | `{r['record']}/` |")
    lines.append(README_END)
    head, rest = text.split(README_BEGIN, 1)
    _, tail = rest.split(README_END, 1)
    EVALS_README.write_text(head + "\n".join(lines) + tail)


def cmd_calibrate(metric: str, record: bool = True) -> None:
    """Compare the judge against hand-scored runs in evals/calibration.jsonl.

    Only scores produced under the live criterion wording count, and each
    comparison is written to evals/calibration/<UTC>/ (rubric, model, seed,
    labeled-set hash, kappa, reliability curve) and appended to history.jsonl,
    so agreement always has a date, a model, and a command next to it.
    """
    criterion = CRITERIA[metric]
    live_sha = criterion_sha(criterion)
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
                if rec["metric"] == metric and rec.get("criterion_sha") == live_sha:
                    judge[rec["run_id"]] = rec  # last write wins

    rows, used, within1, exact = [], [], 0, 0
    for run_id, h in human.items():
        j = judge.get(run_id)
        if not j:
            print(f"[{run_id}] no judge score under criterion {live_sha} — "
                  "run without --calibrate first", file=sys.stderr)
            continue
        used.append(j)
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
    humans, judges = [r[1] for r in rows], [r[2] for r in rows]
    stats = {
        "n": n, "exact": exact, "within1": within1,
        "mean_bias": round(statistics.mean(r[3] for r in rows), 3),
        "kappa": cohen_kappa(humans, judges),
        "kappa_quadratic": cohen_kappa(humans, judges, weights="quadratic"),
    }
    for key in ("kappa", "kappa_quadratic"):
        if stats[key] is not None:
            stats[key] = round(stats[key], 3)
    print(f"\nn={n}  exact={exact}/{n} ({exact/n:.0%})  "
          f"within +/-1={within1}/{n} ({within1/n:.0%})  "
          f"mean bias={stats['mean_bias']:+.2f}  "
          f"kappa={_fmt_k(stats['kappa'])}  quadratic kappa={_fmt_k(stats['kappa_quadratic'])}")
    print(f"criterion={live_sha}  judge={sorted({u.get('judge_model') for u in used})}")

    print(f"\n{'judge score':>11} {'n':>3} {'mean human':>10} {'exact':>6}")
    for c in reliability_curve(rows):
        print(f"{c['judge_score']:>11} {c['n']:>3} {_fmt_k(c['mean_human']):>10} "
              f"{_fmt_k(c['exact_rate']):>6}")

    disagreements = [r for r in rows if abs(r[3]) > 1]
    if disagreements:
        print("\nDisagreements (>1 apart) — this is the lesson:")
        for run_id, h, j, d, reasoning in disagreements:
            print(f"\n  {run_id}: human {h}, judge {j} ({d:+d})\n    judge said: {reasoning}")

    if record:
        out_dir = _write_calibration_record(metric, criterion, human, rows, used, stats)
        print(f"\ncalibration record -> {out_dir}  (history: {CALIBRATION_HISTORY})")


def main():
    p = argparse.ArgumentParser(description="G-Eval scoring over data/runs.jsonl")
    p.add_argument("--metric", default="groundedness", choices=sorted(CRITERIA))
    p.add_argument("--run-id", action="append", dest="run_ids")
    p.add_argument("--regenerate-rubric", action="store_true")
    p.add_argument("--calibrate", action="store_true",
                   help="compare existing scores against evals/calibration.jsonl and "
                        "write a dated record to evals/calibration/<UTC>/")
    p.add_argument("--no-record", action="store_true",
                   help="with --calibrate: print only, write no record")
    p.add_argument("--self-consistency", type=int, metavar="K",
                   help="score each run K times and report the spread; writes to "
                        "data/scores_selfconsistency.jsonl, not scores.jsonl. "
                        "Pair with JUDGE_TEMPERATURE=1.")
    args = p.parse_args()

    if args.calibrate:
        cmd_calibrate(args.metric, record=not args.no_record)
    elif args.self_consistency:
        cmd_self_consistency(args.metric, args.run_ids, args.self_consistency)
    else:
        cmd_score(args.metric, args.run_ids, args.regenerate_rubric)


if __name__ == "__main__":
    main()
