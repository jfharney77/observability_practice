"""Spec 07: LLM triage layer — explain ONLY what the detector flagged.

One call per flagged run with the COMPACT trace (Spec 06 serializer when
available). "benign" is a valid label: it is how false positives get filtered.
"""
import json
import os

from dotenv import load_dotenv

load_dotenv()

from langchain_core.messages import HumanMessage, SystemMessage  # noqa: E402
from langchain_openai import ChatOpenAI  # noqa: E402

LABELS = ["benign", "drop-handoff", "role-confusion", "loop", "bad-verify"]

SYSTEM = (
    "You triage flagged runs of a Planner->Researcher->Writer agent pipeline. "
    "Given a compact trace, classify the run as one of: "
    + ", ".join(LABELS)
    + ". drop-handoff = researcher findings truncated/lost before the writer; "
    "role-confusion = an agent behaving per another agent's role; "
    "loop = repeated identical tool calls / 'no results, try again'; "
    "bad-verify = a claimed validation that never ran; benign = nothing wrong. "
    'Reply with strict JSON only: {"label": ..., "root_cause_agent": '
    '"planner|researcher|writer|none", "explanation": "<one line>"}'
)


def compact(trace: dict) -> str:
    try:
        from tracedbg.serialize import serialize_compact
        return serialize_compact(trace)
    except Exception:
        lines = []
        for s in trace["spans"]:
            toks = s.get("tokens") or {}
            lines.append(
                f"{s['span_id'][:8]} | {s['name']} | {s['kind']} | "
                f"{s.get('duration_ms')}ms | {toks.get('total', 0)}tok | "
                f"in:{str(s.get('input'))[:80]} | out:{str(s.get('output'))[:80]}"
            )
        return "\n".join(lines)


def classify_run(trace: dict) -> dict:
    llm = ChatOpenAI(model=os.getenv("JUDGE_MODEL", "gpt-4o"), temperature=0)
    resp = llm.invoke(
        [SystemMessage(SYSTEM), HumanMessage(f"Trace:\n{compact(trace)}")]
    )
    text = resp.content.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    try:
        out = json.loads(text)
    except json.JSONDecodeError:
        out = {"label": "benign", "root_cause_agent": "none", "explanation": "unparseable"}
    out["tokens"] = (resp.usage_metadata or {}).get("total_tokens", 0)
    return out
