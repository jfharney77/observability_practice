# Implementation specs: build order

The lab README gives the nominal order: 00, then 01–04 (judging track) and
05–07 (observability track), with 05 before 06.

## Deviation: 05 comes before any judge is evaluated

Specs 02–04 are evaluators, and an evaluator's accuracy only means something if
the evaluation set contains known-bad examples. The benign corpus has none that
were planted; its only positives are organic defects (see
`data/traces/CORPUS.md`). So the order for evaluating judges is:

1. **00** base system
2. **05** failure injection: a labeled corpus with known failure types at known
   rates (`data/traces/inject-*.json`, `data/annotations.jsonl`,
   `data/run_labels.jsonl` fields `injection` and `mast_modes`)
3. **01–04** judges, each evaluated on benign **and** injected runs, reporting
   TPR/FPR against those labels (`python -m evals.discrimination` →
   `evals/DISCRIMINATION.md`)
4. **06** localization (scores against 05's annotations), **07** detection

Building a judge before 05 is fine. Publishing its accuracy before it has been
run on 05's positives is not.

## What actually happened

This deviation was written down on 2026-09-13, after every spec was already
built. All commits are dated 2026-07-31, and the Spec 02, 03 and 04 commits come
before the Spec 05 commit. As a result:

| Spec | Evaluated on planted failures? | Status |
|---|---|---|
| 01 G-Eval | No. Scored the 20-run corpus plus demos; calibrated on 10 hand labels. | Re-run on `inject-*` pending |
| 02 pairwise | No. Pairs are `pair-*` benign briefs. | Re-run on benign-vs-injected pairs pending |
| 03 pass^k | Yes, in its own domain: task-02 is a policy trap with a deterministic state check. | OK |
| 04 agent-as-judge | No. `corpus-01..10` only; 3 organic citation positives. | Re-run on `inject-*` pending |
| 05 MAST | Produces the labels. | Built |
| 06 TRAIL | Yes, `inject-*` vs `data/annotations.jsonl`. | OK |
| 07 LumiMAS-lite | Yes, `inject-*` test set. | OK |

`evals/DISCRIMINATION.md` shows the current numbers against the labels that
exist, with an explicit "injected positives seen: 0" column for 01 and 04. The
pending re-runs call a paid API, so they are listed with exact commands in
`../../DEFERRED_ACTIONS.md` instead of being run automatically.
