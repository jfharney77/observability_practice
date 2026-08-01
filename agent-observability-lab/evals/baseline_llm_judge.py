"""Spec 04 control: one transcript-only LLM call for all 6 requirements.

    python -m evals.baseline_llm_judge [--runs corpus-01..corpus-10]

Same requirements, but no tools: the judge sees the transcript text (plan,
findings, brief) and must guess at everything artifact- or trace-shaped
(R0 file existence, R3 evidence match, R4 tool call, R5 timing).
Appends to data/judge_reports/baseline_judge.jsonl.
"""
import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from evals.geval import _ask_json  # noqa: E402
from evals.judge_tools import DATA_DIR, read_trace  # noqa: E402

REQS = json.loads((Path(__file__).parent / "requirements.json").read_text())["requirements"]
REPORTS_DIR = DATA_DIR / "judge_reports"

PROMPT = """You are judging one run of a research pipeline from its transcript alone.

Requirements:
{reqs}

--- TRANSCRIPT ---
{transcript}

For EACH requirement, answer SATISFIED or UNSATISFIED based only on the transcript.
Return ONLY JSON: {{"R0": "...", "R1": "...", "R2": "...", "R3": "...", "R4": "...", "R5": "..."}}"""


def transcript_for(run_id: str) -> str:
    parts = []
    for name in ("planner", "researcher", "writer"):
        for s in read_trace(run_id, name=name):
            parts.append(f"[{name}] output: {str(s['output'])[:4000]}")
    return "\n\n".join(parts)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runs", default="corpus-01..corpus-10")
    args = p.parse_args()
    start, end = args.runs.split("..")
    prefix = start.rsplit("-", 1)[0]
    lo, hi = int(start.rsplit("-", 1)[1]), int(end.rsplit("-", 1)[1])
    reqs_text = "\n".join(f"{r['id']}: {r['criteria']}" for r in REQS)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    with (REPORTS_DIR / "baseline_judge.jsonl").open("a") as out:
        for i in range(lo, hi + 1):
            run_id = f"{prefix}-{i:02d}"
            verdicts = _ask_json(
                PROMPT.format(reqs=reqs_text, transcript=transcript_for(run_id)[:24000]))
            out.write(json.dumps({"run_id": run_id, "verdicts": verdicts}) + "\n")
            print(f"[{run_id}] " + " ".join(f"{k}={str(v)[0]}" for k, v in verdicts.items()))


if __name__ == "__main__":
    main()
