# Spec 01 — A G-Eval-Style Custom Metric

**Paper:** G-Eval (Liu et al., 2023, arXiv 2303.16634).
**Builds on:** Spec 00 (judges the Writer agent's briefs).
**Time budget:** ~2 hours.

## Goal
Implement the G-Eval recipe end to end for ONE custom criterion —
**groundedness**: "every claim in the brief is supported by the researcher's tool
outputs" — and score all existing runs with it.

## Keep it simple
- One criterion, one judge model, one Python file plus a prompt template.
- Skip probability-weighted scoring in v1 (most APIs hide logprobs); use a 1–5
  integer scale and note the limitation.

## Components
1. `evals/geval.py` with two functions:
   - `generate_rubric(criterion_text) -> list[str]` — the auto-CoT step: ask the LLM
     to write its own numbered evaluation steps from the plain-language criterion.
     Cache the rubric to `evals/rubrics/groundedness.json` (generate once, reuse).
   - `score(brief, tool_outputs, rubric) -> {score: int, reasoning: str}` — the
     form-filling step: rubric + evidence + brief in, strict JSON out.
2. `evals/run_geval.py` — CLI that iterates `data/runs.jsonl`, pulls each run's brief
   and tool outputs (from the trace JSON), scores it, appends to
   `data/scores.jsonl` (run_id, metric, score, reasoning).

## Steps
1. Write the criterion in one plain sentence; generate + eyeball the rubric.
2. Implement scoring with strict JSON output; retry once on parse failure.
3. Score all runs from Spec 00; print mean/min/max.
4. **Calibrate:** hand-score 10 runs yourself first, then compare. Compute simple
   agreement (within ±1). This gap is the whole lesson of the metric.

## Success criteria
- `data/scores.jsonl` has a groundedness score for every run.
- You have a written note on where the judge disagreed with you and why.

## Stretch
- Add a second criterion (e.g., "instruction adherence") to prove the recipe
  generalizes with zero new code — only a new criterion sentence.
- If your API exposes logprobs, add probability-weighted scoring and compare score
  distributions (they should de-clump from integers).
