"""Spec 07: trace JSON -> per-run feature vectors.

EPI features (LumiMAS Appendix B, cut to what our trace contract carries) and a
cheap semantic vector (TF-IDF over concatenated GENERATION outputs — offline
substitute for sentence-transformers, see SHOWDOWN.md deviations).
"""
from datetime import datetime
from pathlib import Path

from app import trace_schema
from app.trace_schema import TRACES_DIR  # noqa: F401  -- re-exported for benchmark

EPI_NAMES = [
    "total_duration_ms", "n_llm_calls", "n_tool_calls", "tool_failures",
    "unique_tools", "avg_prompt_tokens", "max_prompt_tokens",
    "avg_completion_tokens", "max_completion_tokens", "avg_output_len",
    "max_output_len", "repetitive_actions", "max_time_gap_ms",
]


def load_trace(path: Path) -> dict:
    return trace_schema.load_trace(Path(path))


def _ts(s):
    return datetime.fromisoformat(s) if s else None


def epi_vector(trace: dict) -> list[float]:
    spans = trace["spans"]
    gens = [s for s in spans if s["kind"] == "GENERATION"]
    tools = [s for s in spans if s["kind"] == "TOOL"]
    root = spans[0] if spans else {}

    prompt_toks = [s["tokens"]["prompt"] for s in gens if s.get("tokens")]
    comp_toks = [s["tokens"]["completion"] for s in gens if s.get("tokens")]
    out_lens = [len(str(s.get("output") or "")) for s in gens]

    repetitive = 0
    for a, b in zip(tools, tools[1:]):
        if a["name"] == b["name"] and a.get("input") == b.get("input"):
            repetitive += 1

    starts = sorted(_ts(s["start_time"]) for s in spans if s.get("start_time"))
    gaps = [(b - a).total_seconds() * 1000 for a, b in zip(starts, starts[1:])]

    avg = lambda xs: sum(xs) / len(xs) if xs else 0.0
    return [
        float(root.get("duration_ms") or 0),
        float(len(gens)),
        float(len(tools)),
        float(sum(1 for s in spans if s.get("level") == "ERROR")),
        float(len({s["name"] for s in tools})),
        avg(prompt_toks), float(max(prompt_toks, default=0)),
        avg(comp_toks), float(max(comp_toks, default=0)),
        avg(out_lens), float(max(out_lens, default=0)),
        float(repetitive),
        float(max(gaps, default=0.0)),
    ]


def semantic_text(trace: dict) -> str:
    """Concatenated LLM outputs — the raw material for the TF-IDF vector."""
    gens = [s for s in trace["spans"] if s["kind"] == "GENERATION"]
    return "\n".join(str(s.get("output") or "") for s in gens)
