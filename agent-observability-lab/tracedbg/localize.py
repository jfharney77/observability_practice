"""Spec 06: TRAIL-style LLM error localization over our own traces.

    python -m tracedbg.localize [--run-id inject-loop-1] [--strategy compact]

Follows TRAIL's judging prompt structure (taxonomy + JSON template + mark only
the FIRST instance of each error) with the MAST modes as the taxonomy so
predictions are comparable to data/annotations.jsonl. Predictions land in
data/predictions/<strategy>/<run_id>.json as [{category, span_id, evidence,
impact}] — [] when the judge finds no failure.
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from evals.geval import _ask_json, _judge_model  # noqa: E402
from tracedbg.serialize import STRATEGIES, load_trace, serialize  # noqa: E402

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PREDICTIONS_DIR = DATA_DIR / "predictions"
TAXONOMY_PATH = Path(__file__).resolve().parent.parent / "failures" / "mast_taxonomy.md"

# Fallback if failures/mast_taxonomy.md is absent: the 14 MAST modes.
MAST_MODES_FALLBACK = """\
1.1 disobey-task-specification: the agent ignores constraints of the task it was given
1.2 disobey-role-specification: the agent acts outside its assigned role
1.3 step-repetition: the same step/tool call is repeated without progress
1.4 loss-of-conversation-history: earlier context is dropped or forgotten
1.5 unaware-of-termination-conditions: the agent does not stop when it should
2.1 conversation-reset: dialogue restarts unexpectedly
2.2 fail-to-ask-for-clarification: proceeds on ambiguity instead of asking
2.3 task-derailment: drifts to a different task than requested
2.4 information-withholding: an agent holds back information others need
2.5 ignored-other-agent-input: output of another agent is ignored
2.6 reasoning-action-mismatch: stated reasoning contradicts the action taken
3.1 premature-termination: ends before the objective is met
3.2 no-or-incomplete-verification: outcomes are not (fully) checked
3.3 incorrect-verification: verification passes when it should fail"""


def taxonomy() -> str:
    if TAXONOMY_PATH.exists():
        return TAXONOMY_PATH.read_text()
    return MAST_MODES_FALLBACK


PROMPT = """You are an expert trace debugger for a 3-agent LLM pipeline \
(Planner -> Researcher -> Writer with web_search/save_brief tools). Below is one \
execution trace. Identify every FAILURE in it, using this taxonomy of failure \
modes (use the mode slug, e.g. "step-repetition", as the category):

{taxonomy}

Rules:
- Mark only the FIRST span where each distinct error occurs.
- span_id must be copied exactly from the trace.
- evidence must be a verbatim snippet from that span.
- impact is LOW, MED, or HIGH.
- If the trace shows no failure, return an empty list.

Return strict JSON: {{"errors": [{{"category": str, "span_id": str, \
"evidence": str, "impact": str}}]}}

TRACE ({strategy} serialization):
{trace}
"""


def localize(run_id: str, strategy: str) -> list[dict]:
    text = serialize(load_trace(run_id), strategy)
    result = _ask_json(PROMPT.format(taxonomy=taxonomy(), strategy=strategy.upper(),
                                     trace=text))
    errors = result.get("errors", [])
    out_dir = PREDICTIONS_DIR / strategy
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{run_id}.json").write_text(json.dumps(errors, indent=2))
    return errors


def main():
    p = argparse.ArgumentParser(description="LLM error localization on traces.")
    p.add_argument("--run-id", action="append", default=None,
                   help="repeatable; default: every inject-* trace")
    p.add_argument("--strategy", choices=STRATEGIES, default=None,
                   help="default: all three")
    p.add_argument("--workers", type=int, default=8)
    args = p.parse_args()

    run_ids = args.run_id or sorted(
        t.stem for t in (DATA_DIR / "traces").glob("inject-*.json"))
    strategies = [args.strategy] if args.strategy else list(STRATEGIES)
    jobs = [(r, s) for s in strategies for r in run_ids]
    print(f"{len(jobs)} localization calls ({_judge_model()}) ...")

    def one(job):
        run_id, strategy = job
        try:
            errs = localize(run_id, strategy)
            return f"[{strategy}/{run_id}] {len(errs)} error(s)"
        except Exception as e:  # keep the batch alive
            return f"[{strategy}/{run_id}] FAILED: {e}"

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for line in pool.map(one, jobs):
            print(line)


if __name__ == "__main__":
    main()
