# Spec 05 — Failure Injection + MAST Annotation Workflow

**Paper:** MAST — Why Do Multi-Agent LLM Systems Fail? (Cemri et al., 2025,
arXiv 2503.13657).
**Builds on:** Spec 00 (its traces are what you annotate).
**Time budget:** ~half a day (most of it is the annotating — that's the point).

## Goal
Deliberately break your multi-agent app in MAST-categorizable ways, then annotate
the resulting traces with MAST failure modes. The output doubles as ground truth
for Spec 06 and labeled anomalies for Spec 07.

## Keep it simple
- 4 injection hooks, each toggled by a CLI flag in `app/run.py`:
  1. `--inject drop-handoff` — Researcher's findings are silently truncated to 100
     chars before reaching Writer (→ inter-agent misalignment: information
     withholding / ignored input).
  2. `--inject role-confusion` — Planner's system prompt is swapped with Writer's
     (→ specification: disobey role specification).
  3. `--inject loop` — Researcher's tool result is replaced with "no results, try
     again" for the first 4 calls (→ specification: step repetition).
  4. `--inject bad-verify` — Writer is told the brief was validated when no check
     ran; skip R-checks (→ verification: incorrect verification).
- Annotation "tool" = a JSONL file and your editor. No UI.

## Components
1. `failures/inject.py` — the four hooks, implemented as wrappers around graph
   nodes/tools (keep app code untouched; monkeypatch or middleware).
2. `failures/mast_taxonomy.md` — the 14 modes with 1-line definitions (write it
   yourself from the paper; internalizing it is the exercise).
3. `data/annotations.jsonl` — one row per finding:
   {run_id, span_id, mast_mode, evidence (verbatim snippet), impact: LOW|MED|HIGH,
   note}. Same shape TRAIL uses — deliberate, Spec 06 depends on it.
4. `failures/run_batch.py` — runs 3 benign + 3 of each injection (15 runs),
   exporting traces as in Spec 00.

## Steps
1. Implement + smoke-test each injection (confirm the failure actually manifests).
2. Run the batch of 15.
3. Annotate all 15 traces in Phoenix / raw JSON — including the benign ones (you
   must be able to say "no failure" too). Target ≥1 annotation per injected run,
   located to a specific span_id.
4. Write `failures/FINDINGS.md`: which modes were obvious from telemetry alone
   (durations, repeat counts) vs. which required reading the text? (This foreshadows
   LumiMAS's EPI-vs-semantic split.)

## Success criteria
- 15 annotated traces; every injected failure mapped to a MAST mode + span.
- You caught at least one failure you did NOT inject (there will be one).

## Stretch
- Add a 5th injection targeting a MAST mode of your choice that the current four
  don't cover.
