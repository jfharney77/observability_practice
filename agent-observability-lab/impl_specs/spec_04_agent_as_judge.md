# Spec 04 — Mini Agent-as-a-Judge over a Requirements DAG

**Paper:** Agent-as-a-Judge (Zhuge et al., 2024, arXiv 2410.10934).
**Builds on:** Spec 00 (judges the app's file outputs + traces).
**Time budget:** ~half a day.

## Goal
Build a stripped-down judge agent with the paper's three winning modules —
**locate, read, ask** — that verifies a small DevAI-style requirements DAG against
the actual workspace and trace, instead of reading a transcript.

## Keep it simple
- Skip the paper's graph, retrieve, planning, and memory modules (their ablation
  showed planning was unstable and memory was harmful — quote that when tempted).
- 6 requirements for the base app's output, as a dependency DAG, e.g.:
  R0 brief file exists at data/briefs/<run>.md → R1 brief has exactly 3 bullets →
  R2 every bullet names a source → R3 (depends R2) each named source appears in a
  web_search tool output in the trace → R4 save_brief tool was actually called →
  R5 (depends R0..R4) run completed under 60s.
- The judge is a plain Python loop over requirements — the "agent" part is that
  each requirement check can call tools; no framework needed.

## Components
1. `evals/requirements.json` — {id, criteria, depends_on[]}.
2. `evals/judge_tools.py` — `locate(pattern) -> paths`, `read(path) -> text`,
   `read_trace(run_id, filter) -> spans` (reuses Spec 00's trace JSON).
3. `evals/agent_judge.py` — topologically sorts requirements; for each, gathers
   evidence via tools, then one LLM `ask(criteria, evidence) -> SATISFIED|UNSATISFIED
   + one-line justification`. Requirements whose dependencies failed are scored
   independently AND flagged (report both, like the paper's (I) vs (D) metrics).
   Output: `data/judge_reports/<run_id>.md`.
4. `evals/baseline_llm_judge.py` — the control: dump the whole transcript + brief to
   one LLM call with the same requirements; parse its per-requirement verdicts.

## Steps
1. Write requirements.json; hand-label 10 runs yourself (ground truth).
2. Build tools + judge loop; run on the 10 runs.
3. Run the transcript-only baseline on the same runs.
4. Compare both against your labels: alignment rate per judge, like Table 3 in the
   paper. Expect the artifact-inspecting judge to win on R0/R3/R4-style checks.

## Success criteria
- A table: requirement × {agent-judge, LLM-judge, you}, with alignment rates.
- Deterministic checks (file exists, tool called) implemented WITHOUT the LLM —
  ask() only where judgment is genuinely needed.

## Stretch
- Feed judge verdicts back as a reward signal: auto-retry the Writer once when R2
  fails, and measure the improvement (the paper's "flywheel" in miniature).
