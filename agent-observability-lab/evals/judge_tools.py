"""Spec 04 judge tools: locate / read / read_trace (the paper's three winning
modules; graph, retrieve, planning and memory are skipped on purpose — the
ablation showed planning unstable and memory harmful).

All paths are under data/. read_trace consumes the Spec 00 trace contract
(data/traces/<run_id>.json, see app/export_traces.py docstring).
"""
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def locate(pattern: str) -> list[str]:
    """Glob under data/, e.g. locate('briefs/corpus-01.md')."""
    return sorted(str(p) for p in DATA_DIR.glob(pattern))


def read(path: str) -> str:
    return Path(path).read_text()


def read_trace(run_id: str, name: str | None = None, kind: str | None = None) -> list[dict]:
    """Spans of a run's trace, optionally filtered by span name and/or kind."""
    trace = json.loads((DATA_DIR / "traces" / f"{run_id}.json").read_text())
    spans = trace["spans"]
    if name is not None:
        spans = [s for s in spans if s["name"] == name]
    if kind is not None:
        spans = [s for s in spans if s["kind"] == kind]
    return spans
