# Spec 02 — Pairwise Judging & Measuring Judge Bias (MT-Bench)

**Paper:** Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena
(Zheng et al., 2023, arXiv 2306.05685).
**Builds on:** Spec 00 + 01.
**Time budget:** ~2 hours.

## Goal
Build a pairwise (A/B) judge for two variants of your Writer agent, reproduce the
paper's **position bias** finding on your own data, and implement its mitigation
(order swapping with consistency filtering).

## Keep it simple
- Two Writer variants only: your current prompt (A) vs. a slightly weaker one (B —
  e.g., remove the "cite sources" instruction). ~20 topics.
- One judge prompt: "Which brief better answers the topic with grounded, cited
  claims? Answer A, B, or TIE, then one sentence why."

## Components
1. `evals/pairwise.py`:
   - `judge(topic, brief_1, brief_2) -> "A"|"B"|"TIE"` (positional: brief_1 is
     always presented first).
   - `judge_swapped(topic, a, b)` — runs judge(a,b) and judge(b,a); returns the
     verdict only if consistent, else "INCONSISTENT".
2. `evals/run_pairwise.py` — generates A and B briefs per topic (reuse Spec 00 app
   with two prompt configs), judges each pair both ways, writes
   `data/pairwise.jsonl` (topic, order, verdict).

## Steps
1. Generate the 20 A/B pairs.
2. Judge every pair in BOTH orders (40 judge calls).
3. Compute: (a) raw win rate for the first-presented answer regardless of identity —
   **that number minus 50% is your position bias**; (b) inconsistency rate;
   (c) final A-vs-B win rate using only consistent verdicts.
4. Bonus check for verbosity bias: correlate verdicts with brief length.

## Success criteria
- A short report (`evals/BIAS_REPORT.md`) with the three numbers above and one
  paragraph interpreting them.
- The order-swapped pipeline is the default judge for all future pairwise evals.

## Stretch
- Reference-guided judging: give the judge a gold brief for 5 topics; measure
  whether inconsistency drops.
