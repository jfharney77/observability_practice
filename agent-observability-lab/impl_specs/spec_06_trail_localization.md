# Spec 06 — TRAIL-Style LLM Error Localization on Your Own Traces

**Paper:** TRAIL (Deshpande et al., 2025, arXiv 2505.08638).
**Builds on:** Spec 00 (trace format) + Spec 05 (annotations = ground truth).
**Time budget:** ~half a day.

## Goal
Have an LLM do the TRAIL task on YOUR traces — output every error with its
category, span_id, evidence, and impact — and score it against your Spec 05
annotations. You are building a tiny private TRAIL and benchmarking one model on it.

## Keep it simple
- Reuse TRAIL's actual judging prompt structure (taxonomy + JSON output template +
  "mark the first instance" rule) — it's in the paper's appendix A.11. Substitute
  your MAST-mode list for their taxonomy so categories match your annotations.
- One judge model, your 15 annotated traces, three serialization strategies. That's
  the whole experiment.

## Components
1. `tracedbg/serialize.py` — three ways to turn a trace JSON into judge input:
   (a) RAW: the span JSON verbatim;
   (b) COMPACT: per-span one-liners — span_id | agent | kind | duration | tokens |
       input head | output head (truncate long fields);
   (c) HIERARCHICAL: compact, but nested by parent_span_id with indentation.
2. `tracedbg/localize.py` — prompt + strict-JSON parse →
   `data/predictions/<strategy>/<run_id>.json` (list of {category, span_id,
   evidence, impact}).
3. `tracedbg/score.py` — against annotations.jsonl compute, per strategy:
   category F1, localization accuracy (span_id exact match), and **joint accuracy**
   (both right). Output `tracedbg/RESULTS.md`.

## Steps
1. Implement the three serializers; check token counts per trace per strategy.
2. Run localization over all 15 traces × 3 strategies (45 calls).
3. Score. Compare your joint accuracy to TRAIL's headline 11% — yours will likely
   be higher (short traces, few categories); write down WHY that's not a
   contradiction (trace length, taxonomy size, injected-vs-organic failures).
4. Note which MAST modes the judge missed most (expect context/handoff failures —
   matching TRAIL's near-zero F1 finding).

## Success criteria
- RESULTS.md with the 3×3 metric table and a paragraph on serialization impact —
  the practical lesson: **how you serialize the trace moves the numbers more than
  prompt wording does.**

## Stretch
- Download 5 real TRAIL traces from HuggingFace (PatronusAI/TRAIL) and run your
  best serializer on them; feel the context-length wall first-hand.
