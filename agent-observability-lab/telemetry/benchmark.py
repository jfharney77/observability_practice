"""Spec 07 showdown: telemetry detectors vs an LLM judge on the injected test set.

    python -m telemetry.benchmark [--skip-llm]

Train = benign corpus traces (15), validation = benign corpus traces (5).
Test = the Spec 05 inject-* traces (injected + their benign controls).
Writes telemetry/SHOWDOWN.md.
"""
import argparse
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from app.corpus_labels import SUBSETS, select_runs  # noqa: E402
from telemetry.classify import LABELS, classify_run, compact  # noqa: E402
from telemetry.detector import Detector  # noqa: E402
from telemetry.features import TRACES_DIR, load_trace  # noqa: E402

OUT_PATH = Path(__file__).parent / "SHOWDOWN.md"

# Which benign-corpus runs the detector learns "normal" from (data/run_labels.jsonl).
# "all" on purpose: only 2/20 corpus runs are clean, too few to fit a forest, so
# Spec 07's normal includes the organic search-limit and citation defects.
# See data/traces/CORPUS.md. Override with --corpus-subset to measure the effect.
CORPUS_SUBSET = "all"


def f1(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return 2 * p * r / (p + r) if p + r else 0.0


def injection_of(run_id: str) -> str:
    """inject-<mode>-<n> -> canonical mode name; anything else -> benign."""
    aliases = {"drop": "drop-handoff", "role": "role-confusion",
               "loop": "loop", "verify": "bad-verify"}
    for key, mode in aliases.items():
        if f"-{key}-" in run_id or mode in run_id:
            return mode
    return "benign"


def evaluate(det: Detector, traces, labels) -> dict:
    start = time.perf_counter()
    flags = det.flag(traces)
    latency_ms = (time.perf_counter() - start) * 1000 / max(len(traces), 1)
    tp = sum(1 for f, l in zip(flags, labels) if f and l)
    fp = sum(1 for f, l in zip(flags, labels) if f and not l)
    fn = sum(1 for f, l in zip(flags, labels) if not f and l)
    tn = sum(1 for f, l in zip(flags, labels) if not f and not l)
    return {
        "flags": flags,
        "acc": (tp + tn) / len(labels) if labels else 0.0,
        "f1": f1(tp, fp, fn),
        "fpr": fp / (fp + tn) if fp + tn else 0.0,
        "latency_ms": latency_ms,
    }


def llm_judge(traces) -> tuple[list[bool], float, int]:
    """Detect-only LLM baseline: anomalous yes/no per trace."""
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_openai import ChatOpenAI

    llm = ChatOpenAI(model=os.getenv("JUDGE_MODEL", "gpt-4o"), temperature=0)
    system = (
        "You monitor a Planner->Researcher->Writer agent pipeline. Given a "
        "compact trace, decide if the run is anomalous (any failure, "
        "truncation, looping, role mix-up, false verification) or a normal "
        'benign run. Reply strict JSON: {"anomalous": true|false}'
    )
    flags, total_ms, total_tokens = [], 0.0, 0
    for t in traces:
        start = time.perf_counter()
        resp = llm.invoke([SystemMessage(system), HumanMessage(compact(t))])
        total_ms += (time.perf_counter() - start) * 1000
        total_tokens += (resp.usage_metadata or {}).get("total_tokens", 0)
        text = resp.content.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
        try:
            flags.append(bool(json.loads(text)["anomalous"]))
        except Exception:
            flags.append(False)
    return flags, total_ms / max(len(traces), 1), total_tokens


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--skip-llm", action="store_true")
    p.add_argument("--corpus-subset", choices=sorted(SUBSETS), default=CORPUS_SUBSET,
                   help=f"benign corpus subset to train/validate on (default: {CORPUS_SUBSET})")
    args = p.parse_args()

    corpus_ids = select_runs(sorted(t.stem for t in TRACES_DIR.glob("corpus-*.json")),
                             args.corpus_subset)
    if len(corpus_ids) < 4:
        raise SystemExit(f"corpus subset {args.corpus_subset!r} has {len(corpus_ids)} "
                         "runs — too few to train and validate a detector")
    corpus = [TRACES_DIR / f"{r}.json" for r in corpus_ids]
    split = len(corpus) * 3 // 4
    train = [load_trace(p) for p in corpus[:split]]
    val = [load_trace(p) for p in corpus[split:]]
    test_paths = sorted(TRACES_DIR.glob("inject-*.json"))
    if not test_paths:
        raise SystemExit("no inject-* traces yet — run failures/run_batch.py first")
    test = [load_trace(p) for p in test_paths]
    truth = [injection_of(t["run_id"]) for t in test]
    labels = [inj != "benign" for inj in truth]
    print(f"corpus subset={args.corpus_subset} "
          f"train={len(train)} val={len(val)} test={len(test)} "
          f"({sum(labels)} injected / {len(labels) - sum(labels)} benign)")

    results, dets = {}, {}
    for mode in ("epi", "semantic", "combined"):
        det = Detector(mode)
        det.fit(train, val)
        dets[mode] = det
        results[mode] = evaluate(det, test, labels)
        r = results[mode]
        print(f"{mode:9s} acc={r['acc']:.2f} f1={r['f1']:.2f} "
              f"fpr={r['fpr']:.2f} {r['latency_ms']:.1f}ms/run")

    judge = None
    if not args.skip_llm:
        jflags, jlat, jtok = llm_judge(test)
        tp = sum(1 for f, l in zip(jflags, labels) if f and l)
        fp = sum(1 for f, l in zip(jflags, labels) if f and not l)
        fn = sum(1 for f, l in zip(jflags, labels) if not f and l)
        tn = sum(1 for f, l in zip(jflags, labels) if not f and not l)
        judge = {"acc": (tp + tn) / len(labels), "f1": f1(tp, fp, fn),
                 "fpr": fp / (fp + tn) if fp + tn else 0.0,
                 "latency_ms": jlat, "tokens": jtok}
        print(f"llm-judge acc={judge['acc']:.2f} f1={judge['f1']:.2f} "
              f"{judge['latency_ms']:.0f}ms/run {judge['tokens']}tok")

    # Per-injection catch table: which family caught which failure mode.
    catch = {}
    for mode in ("epi", "semantic", "combined"):
        flags = results[mode]["flags"]
        catch[mode] = {}
        for inj in sorted(set(truth)):
            idx = [i for i, t in enumerate(truth) if t == inj]
            catch[mode][inj] = f"{sum(1 for i in idx if flags[i])}/{len(idx)}"

    # Triage layer on the best detector's flagged runs.
    best = max(results, key=lambda m: results[m]["f1"])
    triage = []
    if not args.skip_llm:
        for i, flagged in enumerate(results[best]["flags"]):
            if flagged:
                out = classify_run(test[i])
                triage.append({"run_id": test[i]["run_id"], "truth": truth[i],
                               "pred": out.get("label"),
                               "agent": out.get("root_cause_agent"),
                               "why": out.get("explanation")})
                print(f"triage {test[i]['run_id']}: truth={truth[i]} pred={out.get('label')}")

    lines = [
        "# Spec 07 — LumiMAS-Lite Showdown", "",
        f"Corpus subset: `{args.corpus_subset}` (data/run_labels.jsonl). "
        f"Train: {len(train)} benign corpus traces; validation: {len(val)}; "
        f"test: {len(test)} Spec 05 batch traces ({sum(labels)} injected, "
        f"{len(labels) - sum(labels)} benign). Detectors: IsolationForest per "
        "feature family; threshold = min benign validation score − 10 % margin.",
        "",
        "## Detector vs LLM judge", "",
        "| detector | acc | F1 | FPR | latency/run | marginal cost |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for mode in ("epi", "semantic", "combined"):
        r = results[mode]
        lines.append(f"| {mode} | {r['acc']:.2f} | {r['f1']:.2f} | {r['fpr']:.2f} "
                     f"| {r['latency_ms']:.1f} ms | $0 |")
    if judge:
        lines.append(f"| llm-judge (gpt-4o) | {judge['acc']:.2f} | {judge['f1']:.2f} "
                     f"| {judge['fpr']:.2f} | {judge['latency_ms']:.0f} ms "
                     f"| {judge['tokens']} tok total |")
        speedup = judge["latency_ms"] / max(
            results["combined"]["latency_ms"], 1e-6)
        lines += ["", f"Combined detector is ~{speedup:.0f}x faster per run than "
                      "the LLM judge, at zero marginal token cost."]
    lines += ["", "## Which injections each feature family caught", "",
              "| injection | epi | semantic | combined |", "| --- | --- | --- | --- |"]
    for inj in sorted(set(truth)):
        lines.append(f"| {inj} | {catch['epi'][inj]} | {catch['semantic'][inj]} "
                     f"| {catch['combined'][inj]} |")
    if triage:
        lines += ["", f"## Triage layer (flagged by best detector: {best})", "",
                  "| run | truth | predicted | root-cause agent |", "| --- | --- | --- | --- |"]
        for t in triage:
            lines.append(f"| {t['run_id']} | {t['truth']} | {t['pred']} | {t['agent']} |")
        benign_filtered = sum(1 for t in triage if t["truth"] == "benign" and t["pred"] == "benign")
        lines += ["", f"False positives filtered by triage (pred=benign on benign): "
                      f"{benign_filtered}."]
    lines += [
        "", "## Deviations from the spec", "",
        "- Trained on the existing 20-run benign corpus (15 train / 5 val) "
        "instead of 60 fresh runs; test set is the Spec 05 batch instead of "
        "12+12. CORPUS.md defects (search-limit violations) are therefore part "
        "of 'benign' — the detector's normal includes them.",
        "- Semantic vector is TF-IDF (64 dims) over concatenated GENERATION "
        "outputs instead of sentence-transformers — offline and dependency-free.",
        "- Detector is IsolationForest (the spec's sanctioned v1), not an "
        "autoencoder.",
    ]
    OUT_PATH.write_text("\n".join(lines) + "\n")
    print(f"report written to {OUT_PATH}")


if __name__ == "__main__":
    main()
