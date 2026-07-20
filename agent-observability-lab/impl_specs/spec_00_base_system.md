# Spec 00 — Base System: A Tiny, Fully-Traced Multi-Agent App

**Grounding:** OpenTelemetry GenAI semantic conventions; OpenInference standard
(the trace format TRAIL uses).
**Builds on:** nothing — this is the foundation.
**Time budget:** ~half a day with Claude Code.

## Goal
A deliberately small multi-agent application whose every LLM call, tool call, and
agent handoff is visible as OpenTelemetry spans in a local trace UI. Everything else
in this lab consumes its traces and outputs.

## Keep it simple
- Exactly 3 agents in a LangGraph graph: **Planner** → **Researcher** (has 2 tools) →
  **Writer**. Task: "research a topic and produce a 3-bullet brief with sources."
- Tools: (1) a mock `web_search(query)` that returns canned snippets from a local
  JSON fixture (deterministic, offline-friendly), (2) `save_brief(text)` that writes
  to `data/briefs/<run_id>.md`.
- No streaming, no async, no memory store.

## Components
1. `app/graph.py` — the LangGraph 3-agent graph.
2. `app/tools.py` — the two tools.
3. `app/run.py` — CLI: `python -m app.run --topic "..." --run-id <id> [--n 10]`;
   writes a per-run record to `data/runs.jsonl` (run_id, topic, final output,
   wall time, token totals).
4. Instrumentation: OpenInference LangChain/LangGraph instrumentor exporting OTLP to
   a local Phoenix instance (`docker run -p 6006:6006 arizephoenix/phoenix`).
5. `app/export_traces.py` — pulls a run's spans from Phoenix (or captures them via an
   in-process span exporter) and writes raw span JSON to `data/traces/<run_id>.json`.
   **This file format is the contract for specs 05–07.**

## Steps
1. Scaffold repo + venv; install langgraph, openinference-instrumentation-langchain,
   opentelemetry-sdk, arize-phoenix (client), your LLM SDK.
2. Build the graph; verify a single run produces a sensible brief.
3. Wire instrumentation; confirm in Phoenix you can see: 1 root span per run, child
   spans per agent, LLM spans with token counts, tool spans with input/output.
4. Implement trace export to `data/traces/`.
5. Run `--n 20` to build a starter corpus of benign runs.

## Success criteria
- One command runs the app N times and leaves behind: N briefs, N trace JSON files,
  N rows in runs.jsonl.
- In Phoenix you can answer, for any run: which agent ran when, what each tool
  returned, and what each LLM call cost in tokens.

## Stretch
- Add `gen_ai.*` span attributes per the OTel GenAI conventions so your spans are
  standards-compliant, not just OpenInference-shaped.
