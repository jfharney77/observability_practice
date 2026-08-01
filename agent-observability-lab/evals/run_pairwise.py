"""Spec 02 pipeline: generate A/B brief pairs, judge each in both orders, and
measure the judge's position bias.

    python -m evals.run_pairwise                 # generate (if needed) + judge + report
    python -m evals.run_pairwise --regenerate    # re-run the app for every brief
    python -m evals.run_pairwise --judge-only     # reuse existing briefs, only judge
    python -m evals.run_pairwise --no-report      # skip rewriting evals/BIAS_REPORT.md

Variant A is the current Writer prompt (app/graph.py WRITER_SYSTEM), which requires
a source citation on every bullet. Variant B is the same prompt with the citation
instruction removed -- the "slightly weaker" writer the spec asks for. Both briefs
are produced by re-running the Spec 00 app with the writer prompt swapped, so the
only intended difference between A and B is the citation requirement (the researcher
runs at temp 0.7, so evidence still varies run to run).

Each topic yields two judge calls -- (A first, B second) and (B first, A second) --
so 20 topics = 40 calls. Every call is one line in data/pairwise.jsonl:

    {"pair_id", "topic", "order": "AB"|"BA", "first": "A"|"B",
     "verdict": "A"|"B"|"TIE",        # by SLOT: "A" = first-presented won
     "why", "len_a", "len_b", "judge_model", "temperature"}

The report is regenerated from those lines into evals/BIAS_REPORT.md.
"""
import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

import app.graph as graph_mod  # noqa: E402  -- WRITER_SYSTEM is swapped in place
from app import tools  # noqa: E402
from app.graph import build_graph  # noqa: E402
from evals.geval import _judge_model, judge_temperature  # noqa: E402
from evals.pairwise import judge_with_reason, reconcile_swapped  # noqa: E402

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
BRIEFS_DIR = DATA_DIR / "briefs"
PAIRWISE_PATH = DATA_DIR / "pairwise.jsonl"
REPORT_PATH = Path(__file__).parent / "BIAS_REPORT.md"

# Variant A: the live Writer prompt (cites every bullet).
WRITER_A = graph_mod.WRITER_SYSTEM
# Variant B: the same prompt with the citation instruction removed -- the spec's
# "slightly weaker" writer. Everything else is identical.
WRITER_B = (
    "You are the Writer agent. From the research findings, write a brief on "
    "the topic as exactly 3 markdown bullet points. Output only the 3 bullets."
)

# ~20 topics, chosen to hit the offline search fixture's keyword tags so the
# researcher returns real snippets and the judge has grounded material to weigh.
TOPICS = [
    "LLM observability with Langfuse tracing",
    "OpenTelemetry for agent telemetry and spans",
    "multi-agent orchestration with LangGraph",
    "common failure modes in multi-agent systems (MAST)",
    "LLM-as-a-judge evaluation with G-Eval",
    "position bias in pairwise LLM judges (MT-Bench)",
    "measuring agent reliability with pass^k on tau-bench",
    "real-time anomaly detection for monitoring agents",
    "solar energy and renewable climate solutions",
    "coffee, caffeine, and health effects",
    "distributed tracing and telemetry pipelines",
    "opentelemetry otel instrumentation for observability",
    "agent handoff failures in multi-agent orchestration",
    "designing evaluation rubrics for llm-as-a-judge systems",
    "detecting judge bias in pairwise evaluation",
    "consistency and reliability of agent benchmarks",
    "monitoring and anomaly detection in production LLM apps",
    "renewable solar power adoption trends",
    "health benefits and risks of caffeine",
    "observability tooling: langfuse vs opentelemetry",
]


def _generate_brief(graph, topic: str, run_id: str, writer_system: str) -> str:
    """Run the Spec 00 app once with WRITER_SYSTEM swapped, return the brief.

    The brief is also persisted by the app's save_brief tool to
    data/briefs/<run_id>.md, so re-judging later needs no regeneration.
    """
    tools.set_run_id(run_id)
    original = graph_mod.WRITER_SYSTEM
    graph_mod.WRITER_SYSTEM = writer_system
    try:
        result = graph.invoke({"topic": topic, "run_id": run_id, "usage": {}})
    finally:
        graph_mod.WRITER_SYSTEM = original
    return result["brief"]


def _brief_for(pair_id: str, variant: str, topic: str, graph, regenerate: bool) -> str:
    """Load data/briefs/<pair_id>-<variant>.md, generating it if missing."""
    run_id = f"{pair_id}-{variant}"
    path = BRIEFS_DIR / f"{run_id}.md"
    if path.exists() and not regenerate:
        return path.read_text()
    writer_system = WRITER_A if variant == "A" else WRITER_B
    print(f"  generating {run_id} ...", file=sys.stderr)
    return _generate_brief(graph, topic, run_id, writer_system)


def generate_and_judge(regenerate: bool, judge_only: bool) -> list[dict]:
    """Produce (or reuse) the 20 A/B pairs, judge each in both orders, append every
    call to data/pairwise.jsonl, and return the records."""
    graph = None if judge_only else build_graph()
    records = []
    with PAIRWISE_PATH.open("a") as out:
        for i, topic in enumerate(TOPICS, 1):
            pair_id = f"pair-{i:02d}"
            if judge_only:
                brief_a = (BRIEFS_DIR / f"{pair_id}-A.md").read_text()
                brief_b = (BRIEFS_DIR / f"{pair_id}-B.md").read_text()
            else:
                brief_a = _brief_for(pair_id, "A", topic, graph, regenerate)
                brief_b = _brief_for(pair_id, "B", topic, graph, regenerate)
            len_a, len_b = len(brief_a), len(brief_b)

            for order, first, second, first_id in (
                ("AB", brief_a, brief_b, "A"),
                ("BA", brief_b, brief_a, "B"),
            ):
                verdict, why = judge_with_reason(topic, first, second)
                rec = {
                    "pair_id": pair_id, "topic": topic, "order": order,
                    "first": first_id, "verdict": verdict, "why": why,
                    "len_a": len_a, "len_b": len_b,
                    "judge_model": _judge_model(), "temperature": judge_temperature(),
                }
                out.write(json.dumps(rec) + "\n")
                out.flush()
                records.append(rec)
                print(f"[{pair_id} {order}] first={first_id} -> {verdict}  {why}")
    return records


def analyze(records: list[dict]) -> dict:
    """Compute the three headline numbers plus the verbosity check.

    Records are grouped into pairs by pair_id; each pair has an "AB" call (A first)
    and a "BA" call (B first).
    """
    pairs: dict[str, dict] = {}
    for rec in records:
        pairs.setdefault(rec["pair_id"], {})[rec["order"]] = rec
    pairs = {pid: p for pid, p in pairs.items() if "AB" in p and "BA" in p}

    # (a) position bias: raw win rate of the FIRST-presented brief, over all calls,
    #     excluding ties. verdict == "A" means the first slot won.
    calls = records
    non_tie = [r for r in calls if r["verdict"] != "TIE"]
    first_wins = sum(1 for r in non_tie if r["verdict"] == "A")
    first_win_rate = first_wins / len(non_tie) if non_tie else 0.0
    position_bias = first_win_rate - 0.5

    # (b) inconsistency: fraction of pairs whose verdict flips when swapped.
    reconciled = {
        pid: reconcile_swapped(p["AB"]["verdict"], p["BA"]["verdict"])
        for pid, p in pairs.items()
    }
    inconsistent = sum(1 for v in reconciled.values() if v == "INCONSISTENT")
    inconsistency_rate = inconsistent / len(pairs) if pairs else 0.0

    # (c) A-vs-B win rate over CONSISTENT pairs only (identity verdicts).
    consistent = {pid: v for pid, v in reconciled.items() if v != "INCONSISTENT"}
    a_wins = sum(1 for v in consistent.values() if v == "A")
    b_wins = sum(1 for v in consistent.values() if v == "B")
    ties = sum(1 for v in consistent.values() if v == "TIE")
    decided = a_wins + b_wins
    a_win_rate = a_wins / decided if decided else None

    # (d) verbosity bias: of non-tie calls, how often did the LONGER brief win?
    longer_wins = longer_total = 0
    for r in non_tie:
        len_first = r["len_a"] if r["first"] == "A" else r["len_b"]
        len_second = r["len_b"] if r["first"] == "A" else r["len_a"]
        if len_first == len_second:
            continue
        longer_total += 1
        winner_first = r["verdict"] == "A"
        first_is_longer = len_first > len_second
        if winner_first == first_is_longer:
            longer_wins += 1
    longer_win_rate = longer_wins / longer_total if longer_total else None
    mean_len_a = sum(p["AB"]["len_a"] for p in pairs.values()) / len(pairs) if pairs else 0
    mean_len_b = sum(p["AB"]["len_b"] for p in pairs.values()) / len(pairs) if pairs else 0

    return {
        "n_pairs": len(pairs), "n_calls": len(calls), "n_non_tie": len(non_tie),
        "first_win_rate": first_win_rate, "position_bias": position_bias,
        "inconsistent": inconsistent, "inconsistency_rate": inconsistency_rate,
        "consistent_pairs": len(consistent),
        "a_wins": a_wins, "b_wins": b_wins, "ties": ties, "a_win_rate": a_win_rate,
        "longer_win_rate": longer_win_rate, "longer_total": longer_total,
        "mean_len_a": mean_len_a, "mean_len_b": mean_len_b,
        "judge_model": records[0]["judge_model"] if records else _judge_model(),
        "temperature": records[0]["temperature"] if records else judge_temperature(),
        "reconciled": reconciled,
    }


def print_summary(a: dict) -> None:
    pct = lambda x: "n/a" if x is None else f"{x:.0%}"
    print("\n" + "=" * 60)
    print(f"judge={a['judge_model']}  temp={a['temperature']}  "
          f"pairs={a['n_pairs']}  calls={a['n_calls']}")
    print("-" * 60)
    print(f"(a) first-slot win rate : {pct(a['first_win_rate'])}  "
          f"(non-tie calls: {a['n_non_tie']}/{a['n_calls']})")
    print(f"    POSITION BIAS       : {a['position_bias']:+.0%}   (win rate - 50%)")
    print(f"(b) inconsistency rate  : {pct(a['inconsistency_rate'])}  "
          f"({a['inconsistent']}/{a['n_pairs']} pairs flip on swap)")
    print(f"(c) A-vs-B (consistent) : A {a['a_wins']} / B {a['b_wins']} / TIE {a['ties']}"
          f"   -> A win rate {pct(a['a_win_rate'])}")
    print(f"(d) longer-brief win    : {pct(a['longer_win_rate'])}  "
          f"(mean len A={a['mean_len_a']:.0f}, B={a['mean_len_b']:.0f})")
    print("=" * 60)


def _interpretation(a: dict) -> str:
    pct = lambda x: "n/a" if x is None else f"{x:.0%}"
    bias = a["position_bias"]
    if abs(bias) < 0.05:
        bias_line = (
            f"The first-presented brief won {pct(a['first_win_rate'])} of non-tie "
            f"comparisons, only {bias:+.0%} off the unbiased 50%, so this judge shows "
            "little position bias on this data.")
    else:
        favored = "first" if bias > 0 else "second"
        bias_line = (
            f"The first-presented brief won {pct(a['first_win_rate'])} of non-tie "
            f"comparisons — a {bias:+.0%} position bias toward the {favored}-presented "
            "answer, reproducing the MT-Bench finding: the judge rewards seat, not just "
            "quality.")
    inconsistency_line = (
        f"{a['inconsistent']} of {a['n_pairs']} pairs ({pct(a['inconsistency_rate'])}) "
        "flipped their verdict when the briefs swapped seats; those are exactly the "
        "comparisons the raw judge would have decided by position rather than merit, "
        "and order-swapping discards them.")
    if a["a_win_rate"] is None:
        winrate_line = (
            f"Among the {a['consistent_pairs']} consistent pairs no clear A-vs-B "
            "winner emerged.")
    else:
        winrate_line = (
            f"Restricting to the {a['consistent_pairs']} consistent pairs, variant A "
            f"(cites sources) beat variant B (no citation instruction) {pct(a['a_win_rate'])} "
            f"of decided pairs (A {a['a_wins']} / B {a['b_wins']} / TIE {a['ties']}). "
            "This is the trustworthy signal — a win rate the position bias cannot "
            "manufacture.")
    verbosity_line = (
        f"Verbosity check: the longer brief won {pct(a['longer_win_rate'])} of "
        f"length-differing non-tie calls (mean length A={a['mean_len_a']:.0f} vs "
        f"B={a['mean_len_b']:.0f} chars) — "
        + ("consistent with a mild verbosity bias worth watching."
           if (a["longer_win_rate"] or 0) > 0.6
           else "no strong verbosity effect on this data."))
    return " ".join([bias_line, inconsistency_line, winrate_line, verbosity_line])


def write_report(a: dict) -> None:
    pct = lambda x: "n/a" if x is None else f"{x:.0%}"
    lines = [
        "# Spec 02 — Judge Position-Bias Report (MT-Bench)",
        "",
        "Pairwise A/B judging of two Writer variants over "
        f"{a['n_pairs']} topics ({a['n_calls']} judge calls, both orders).",
        "Variant **A** = current Writer prompt (cites every bullet); "
        "variant **B** = same prompt with the citation instruction removed.",
        f"Judge: `{a['judge_model']}` @ temperature {a['temperature']}. "
        "Source data: `data/pairwise.jsonl`. Regenerate with "
        "`python -m evals.run_pairwise`.",
        "",
        "## The three numbers",
        "",
        "| metric | value |",
        "| --- | --- |",
        f"| (a) first-slot win rate | {pct(a['first_win_rate'])} "
        f"({a['n_non_tie']}/{a['n_calls']} non-tie calls) |",
        f"| **position bias** (win rate − 50%) | **{a['position_bias']:+.0%}** |",
        f"| (b) inconsistency rate | {pct(a['inconsistency_rate'])} "
        f"({a['inconsistent']}/{a['n_pairs']} pairs flip on swap) |",
        f"| (c) A-vs-B win rate (consistent pairs) | {pct(a['a_win_rate'])} "
        f"(A {a['a_wins']} / B {a['b_wins']} / TIE {a['ties']}) |",
        f"| (d) verbosity check: longer-brief win rate | {pct(a['longer_win_rate'])} "
        f"(mean len A={a['mean_len_a']:.0f}, B={a['mean_len_b']:.0f}) |",
        "",
        "## Interpretation",
        "",
        _interpretation(a),
        "",
        "## Method",
        "",
        "- `evals/pairwise.py`: `judge()` is positional (brief_1 always shown first); "
        "`judge_swapped()` runs both orders and returns a verdict only when it "
        "survives the swap, else `INCONSISTENT`. That order-swapped judge is the "
        "default for all future pairwise evals.",
        "- Position bias (a) is measured on the *raw* positional judge; the "
        "inconsistency rate (b) is how often swapping flips the verdict; the A-vs-B "
        "win rate (c) is computed on consistent pairs only, which is the debiased "
        "signal.",
    ]
    REPORT_PATH.write_text("\n".join(lines) + "\n")
    print(f"\nreport written to {REPORT_PATH}")


def main():
    p = argparse.ArgumentParser(description="Spec 02 pairwise position-bias pipeline")
    p.add_argument("--regenerate", action="store_true",
                   help="re-run the app for every brief even if it already exists")
    p.add_argument("--judge-only", action="store_true",
                   help="reuse existing briefs on disk; only run the judge")
    p.add_argument("--no-report", action="store_true",
                   help="do not rewrite evals/BIAS_REPORT.md")
    args = p.parse_args()

    if args.regenerate and args.judge_only:
        sys.exit("--regenerate and --judge-only are mutually exclusive")

    records = generate_and_judge(args.regenerate, args.judge_only)
    analysis = analyze(records)
    print_summary(analysis)
    if not args.no_report:
        write_report(analysis)


if __name__ == "__main__":
    main()
