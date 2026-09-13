"""Spec 04 agent-as-a-judge: a plain loop over a requirements DAG.

    python -m evals.agent_judge [--run-id corpus-01 | --runs corpus-01..corpus-10]
    python -m evals.agent_judge --run-id inject-drop-1 --run-id inject-benign-1   # repeatable

Deterministic requirements (R0 file exists, R4 tool called, R5 wall time) never
touch an LLM. R1–R3 gather evidence with locate/read/read_trace, then one ask()
call each. Requirements are scored independently even when a dependency failed,
but flagged dep_failed — the paper's (I) vs (D) distinction.

Per run: data/judge_reports/<run_id>.md plus a line in
data/judge_reports/agent_judge.jsonl (machine-readable, for the comparison).
"""
import argparse
import json
from graphlib import TopologicalSorter
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from evals.geval import _ask_json  # noqa: E402  -- same strict-JSON idiom
from evals.judge_tools import DATA_DIR, locate, read, read_trace  # noqa: E402

REPORTS_DIR = DATA_DIR / "judge_reports"
REQS = json.loads((Path(__file__).parent / "requirements.json").read_text())["requirements"]

ASK_PROMPT = """You are verifying ONE requirement about a research brief.

Requirement: {criteria}

--- EVIDENCE ---
{evidence}

Return ONLY JSON: {{"verdict": "SATISFIED"|"UNSATISFIED", "justification": "<one line>"}}"""


def ask(criteria: str, evidence: str) -> dict:
    out = _ask_json(ASK_PROMPT.format(criteria=criteria, evidence=evidence[:12000]))
    return {"verdict": out["verdict"], "justification": out.get("justification", "")}


def _wall_time(run_id: str) -> float | None:
    for line in (DATA_DIR / "runs.jsonl").read_text().splitlines():
        rec = json.loads(line)
        if rec["run_id"] == run_id:
            return rec["wall_time_s"]
    return None


def _search_outputs(run_id: str) -> str:
    spans = read_trace(run_id, name="web_search", kind="TOOL")
    return "\n".join(str(s["output"]) for s in spans)


def check(req: dict, run_id: str) -> dict:
    """Evidence-gathering + verdict for one requirement. R0/R4/R5 deterministic."""
    rid = req["id"]
    if rid == "R0":
        found = locate(f"briefs/{run_id}.md")
        return {"verdict": "SATISFIED" if found else "UNSATISFIED",
                "justification": f"locate -> {found or 'no file'}", "method": "deterministic"}
    if rid == "R4":
        spans = read_trace(run_id, name="save_brief", kind="TOOL")
        return {"verdict": "SATISFIED" if spans else "UNSATISFIED",
                "justification": f"{len(spans)} save_brief TOOL span(s) in trace",
                "method": "deterministic"}
    if rid == "R5":
        wt = _wall_time(run_id)
        ok = wt is not None and wt < 60
        return {"verdict": "SATISFIED" if ok else "UNSATISFIED",
                "justification": f"wall_time_s={wt}", "method": "deterministic"}

    brief_paths = locate(f"briefs/{run_id}.md")
    brief = read(brief_paths[0]) if brief_paths else "(brief file missing)"
    if rid in ("R1", "R2"):
        evidence = f"BRIEF:\n{brief}"
    else:  # R3: brief + what the searches actually returned
        evidence = f"BRIEF:\n{brief}\n\nWEB_SEARCH TOOL OUTPUTS:\n{_search_outputs(run_id)}"
    return ask(req["criteria"], evidence) | {"method": "ask"}


def judge_run(run_id: str) -> dict:
    order = list(TopologicalSorter(
        {r["id"]: set(r["depends_on"]) for r in REQS}).static_order())
    by_id = {r["id"]: r for r in REQS}
    results: dict[str, dict] = {}
    for rid in order:
        req = by_id[rid]
        res = check(req, run_id)
        res["dep_failed"] = any(
            results[d]["verdict"] == "UNSATISFIED" for d in req["depends_on"])
        results[rid] = res
    return results


def write_report(run_id: str, results: dict) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    lines = [f"# Agent-judge report — {run_id}", ""]
    for rid, r in results.items():
        flag = "  ⚑ dependency failed" if r["dep_failed"] else ""
        lines.append(f"- **{rid}** [{r['method']}]: {r['verdict']}{flag} — {r['justification']}")
    (REPORTS_DIR / f"{run_id}.md").write_text("\n".join(lines) + "\n")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run-id", action="append", default=None,
                   help="repeatable; use for inject-* runs (unpadded numbers)")
    p.add_argument("--runs", default="corpus-01..corpus-10",
                   help="range like corpus-01..corpus-10")
    args = p.parse_args()
    if args.run_id:
        run_ids = args.run_id
    else:
        start, end = args.runs.split("..")
        prefix = start.rsplit("-", 1)[0]
        lo, hi = int(start.rsplit("-", 1)[1]), int(end.rsplit("-", 1)[1])
        run_ids = [f"{prefix}-{i:02d}" for i in range(lo, hi + 1)]

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    with (REPORTS_DIR / "agent_judge.jsonl").open("a") as out:
        for run_id in run_ids:
            results = judge_run(run_id)
            write_report(run_id, results)
            out.write(json.dumps({"run_id": run_id, "results": results}) + "\n")
            verdicts = " ".join(f"{k}={v['verdict'][0]}" for k, v in results.items())
            print(f"[{run_id}] {verdicts}")


if __name__ == "__main__":
    main()
