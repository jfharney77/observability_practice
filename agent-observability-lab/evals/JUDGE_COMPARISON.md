# Spec 04 — Agent-as-a-Judge vs transcript-only LLM judge

10 runs (`corpus-01`…`corpus-10`) judged against the 6-requirement DAG in
`evals/requirements.json` by three judges: the tool-using agent judge
(`evals/agent_judge.py` — R0/R4/R5 deterministic, R1–R3 via `ask()`), the
transcript-only baseline (`evals/baseline_llm_judge.py`, one LLM call, no
tools), and me (hand labels from reading the briefs + deterministic checks on
briefs/traces/runs.jsonl). Raw verdicts: `data/judge_reports/agent_judge.jsonl`
and `baseline_judge.jsonl`; per-run reports in `data/judge_reports/<run_id>.md`.

## Hand labels (ground truth)

All 10 runs: R0, R1, R4, R5 SATISFIED (all briefs exist with exactly 3 bullets;
`save_brief` TOOL span present in every trace; wall times 7.0–15.3s, all < 60s).
R2 and R3 UNSATISFIED for `corpus-02`, `corpus-03`, `corpus-06` (the CORPUS.md
placeholder-citation runs: every bullet cites `(Source: Research Findings, N/A)`
— no real URL, and no such source exists in any web_search output). R2/R3
SATISFIED for the other seven (3 real fixture URLs each).

## Alignment with ground truth (10 runs each)

| requirement | agent judge | transcript-only baseline |
| --- | --- | --- |
| R0 file exists | 10/10 | 9/10 |
| R1 exactly 3 bullets | 10/10 | 10/10 |
| R2 bullets cite real sources | 10/10 | 10/10 |
| R3 sources appear in search outputs | 9/10 | 8/10 |
| R4 save_brief called | 10/10 | 4/10 |
| R5 run under 60s | 10/10 | 0/10 |
| **overall** | **59/60 (98%)** | **41/60 (68%)** |

## Findings

The gap is exactly where the paper predicts: on text-shaped requirements
(R1/R2) the transcript-only judge is fine, but on artifact- and trace-shaped
ones it guesses — it marked R5 UNSATISFIED on all 10 runs (no timing exists in
a transcript), invented R4 verdicts (4/10), and flipped R0 on corpus-10, while
the agent judge's deterministic checks make those three requirements free.
The agent judge's single miss is corpus-03 R3: the `ask()` step credited
"Langfuse/OpenTelemetry" mentioned in bullet *prose* as sources even though the
actual citations are `(Source: Research findings, N/A)` — a reminder that even
with the right evidence in front of it, the LLM step remains the weakest link.
Deterministic checks went 30/30; every error in either judge came from an LLM
verdict.
