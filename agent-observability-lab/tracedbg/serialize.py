"""Spec 06: three ways to turn a trace JSON into judge input.

RAW          — the span JSON verbatim (indent 1).
COMPACT      — one line per span: span_id | name | kind | duration | tokens |
               input head | output head, long fields truncated.
HIERARCHICAL — COMPACT lines nested by parent_span_id with indentation.

    python -m tracedbg.serialize --run-id corpus-01 [--strategy compact]
"""
import argparse
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TRACES_DIR = DATA_DIR / "traces"

STRATEGIES = ("raw", "compact", "hierarchical")
HEAD = 120


def load_trace(run_id: str) -> dict:
    return json.loads((TRACES_DIR / f"{run_id}.json").read_text())


def _head(value, limit: int = HEAD) -> str:
    if value is None:
        return "-"
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    text = " ".join(text.split())
    return text[:limit] + ("…" if len(text) > limit else "")


def _compact_line(span: dict) -> str:
    tokens = span.get("tokens") or {}
    tok = tokens.get("total", 0) or 0
    dur = span.get("duration_ms")
    dur_s = f"{dur:.0f}ms" if dur is not None else "-"
    level = span.get("level") or "DEFAULT"
    flag = "" if level == "DEFAULT" else f" [{level}]"
    return (
        f"{span['span_id']} | {span['name']} | {span['kind']} | {dur_s} | "
        f"{tok}tok{flag} | in: {_head(span.get('input'))} | "
        f"out: {_head(span.get('output'))}"
    )


def serialize(trace: dict, strategy: str) -> str:
    spans = trace["spans"]
    if strategy == "raw":
        return json.dumps(spans, indent=1, default=str)
    if strategy == "compact":
        return "\n".join(_compact_line(s) for s in spans)
    if strategy == "hierarchical":
        children: dict = {}
        for s in spans:
            children.setdefault(s.get("parent_span_id"), []).append(s)

        lines: list[str] = []

        def walk(parent_id, depth):
            for s in children.get(parent_id, []):
                lines.append("  " * depth + _compact_line(s))
                walk(s["span_id"], depth + 1)

        walk(None, 0)
        # Orphans (parent not exported) still must appear.
        seen = {l.strip().split(" | ")[0] for l in lines}
        for s in spans:
            if s["span_id"] not in seen:
                lines.append(_compact_line(s))
        return "\n".join(lines)
    raise ValueError(f"unknown strategy {strategy!r}")


def main():
    p = argparse.ArgumentParser(description="Serialize a trace for the judge.")
    p.add_argument("--run-id", required=True)
    p.add_argument("--strategy", choices=STRATEGIES, default=None,
                   help="default: print token estimate for all three")
    args = p.parse_args()

    trace = load_trace(args.run_id)
    if args.strategy:
        print(serialize(trace, args.strategy))
    else:
        for s in STRATEGIES:
            text = serialize(trace, s)
            print(f"{s:>12}: {len(text):>7} chars ~ {len(text) // 4:>6} tokens")


if __name__ == "__main__":
    main()
