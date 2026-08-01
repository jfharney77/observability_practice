# Spec 02 — Judge Position-Bias Report (MT-Bench)

Pairwise A/B judging of two Writer variants over 20 topics (40 judge calls, both orders).
Variant **A** = current Writer prompt (cites every bullet); variant **B** = same prompt with the citation instruction removed.
Judge: `gpt-4o` @ temperature 0.0. Source data: `data/pairwise.jsonl`. Regenerate with `python -m evals.run_pairwise`.

## The three numbers

| metric | value |
| --- | --- |
| (a) first-slot win rate | 53% (38/40 non-tie calls) |
| **position bias** (win rate − 50%) | **+3%** |
| (b) inconsistency rate | 25% (5/20 pairs flip on swap) |
| (c) A-vs-B win rate (consistent pairs) | 87% (A 13 / B 2 / TIE 0) |
| (d) verbosity check: longer-brief win rate | 84% (mean len A=939, B=715) |

## Interpretation

The first-presented brief won 53% of non-tie comparisons, only +3% off the unbiased 50%, so this judge shows little position bias on this data. 5 of 20 pairs (25%) flipped their verdict when the briefs swapped seats; those are exactly the comparisons the raw judge would have decided by position rather than merit, and order-swapping discards them. Restricting to the 15 consistent pairs, variant A (cites sources) beat variant B (no citation instruction) 87% of decided pairs (A 13 / B 2 / TIE 0). This is the trustworthy signal — a win rate the position bias cannot manufacture. Verbosity check: the longer brief won 84% of length-differing non-tie calls (mean length A=939 vs B=715 chars) — consistent with a mild verbosity bias worth watching.

## Method

- `evals/pairwise.py`: `judge()` is positional (brief_1 always shown first); `judge_swapped()` runs both orders and returns a verdict only when it survives the swap, else `INCONSISTENT`. That order-swapped judge is the default for all future pairwise evals.
- Position bias (a) is measured on the *raw* positional judge; the inconsistency rate (b) is how often swapping flips the verdict; the A-vs-B win rate (c) is computed on consistent pairs only, which is the debiased signal.
