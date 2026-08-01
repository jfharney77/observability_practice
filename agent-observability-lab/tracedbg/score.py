"""Spec 06: score predictions against Spec 05's annotations.

    python -m tracedbg.score            # all strategies, writes RESULTS metrics

Per strategy:
- category F1     — micro-averaged over (run, category) pairs; an annotation
                    row with mast_mode "none" means the run is benign and any
                    prediction there is a false positive.
- localization    — of the category-matched predictions, fraction whose
                    span_id equals the annotated span.
- joint accuracy  — fraction of ALL annotated failures where the judge got
                    category AND span_id right (TRAIL's headline metric).
"""
import json
import re
from collections import defaultdict
from pathlib import Path

from tracedbg.serialize import STRATEGIES

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ANNOTATIONS_PATH = DATA_DIR / "annotations.jsonl"
PREDICTIONS_DIR = DATA_DIR / "predictions"


def norm_mode(mode: str) -> str:
    """'1.3 step-repetition', 'step-repetition', '1.3' → comparable slug."""
    mode = (mode or "").strip().lower()
    m = re.match(r"^(\d\.\d)\s*(.*)$", mode)
    num, rest = (m.group(1), m.group(2)) if m else (None, mode)
    slug = re.sub(r"[^a-z-]", "", rest.replace(" ", "-")).strip("-")
    return slug or num or mode


def load_annotations() -> dict:
    """run_id -> list of {mast_mode, span_id, ...}; 'none' rows -> empty list."""
    per_run: dict = defaultdict(list)
    for line in ANNOTATIONS_PATH.read_text().splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec["mast_mode"] == "none":
            per_run.setdefault(rec["run_id"], [])
        else:
            per_run[rec["run_id"]].append(rec)
    return dict(per_run)


def score_strategy(strategy: str, annotations: dict) -> dict:
    tp = fp = fn = 0
    loc_hits = loc_total = 0
    joint_hits = joint_total = 0
    missed_modes: dict = defaultdict(int)
    for run_id, truth in annotations.items():
        pred_path = PREDICTIONS_DIR / strategy / f"{run_id}.json"
        preds = json.loads(pred_path.read_text()) if pred_path.exists() else []
        truth_by_mode = {norm_mode(t["mast_mode"]): t for t in truth}
        pred_modes = {norm_mode(p.get("category")) for p in preds}
        for mode, t in truth_by_mode.items():
            joint_total += 1
            if mode in pred_modes:
                tp += 1
                p = next(p for p in preds if norm_mode(p.get("category")) == mode)
                loc_total += 1
                if p.get("span_id") == t["span_id"]:
                    loc_hits += 1
                    joint_hits += 1
            else:
                fn += 1
                missed_modes[mode] += 1
        fp += len([p for p in preds if norm_mode(p.get("category")) not in truth_by_mode])
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "strategy": strategy, "tp": tp, "fp": fp, "fn": fn,
        "precision": precision, "recall": recall, "f1": f1,
        "localization": loc_hits / loc_total if loc_total else 0.0,
        "joint": joint_hits / joint_total if joint_total else 0.0,
        "missed_modes": dict(missed_modes),
    }


def main():
    annotations = load_annotations()
    n_failures = sum(len(v) for v in annotations.values())
    print(f"{len(annotations)} annotated runs, {n_failures} failure annotations\n")
    results = [score_strategy(s, annotations) for s in STRATEGIES]
    header = f"{'strategy':>14} | {'P':>5} | {'R':>5} | {'F1':>5} | {'loc':>5} | {'joint':>5}"
    print(header)
    print("-" * len(header))
    for r in results:
        print(f"{r['strategy']:>14} | {r['precision']:.2f}  | {r['recall']:.2f}  | "
              f"{r['f1']:.2f}  | {r['localization']:.2f}  | {r['joint']:.2f}")
    print()
    for r in results:
        if r["missed_modes"]:
            print(f"{r['strategy']} missed: {r['missed_modes']}")
    return results


if __name__ == "__main__":
    main()
