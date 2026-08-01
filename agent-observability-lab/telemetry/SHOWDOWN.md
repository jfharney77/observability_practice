# Spec 07 — LumiMAS-Lite Showdown

Train: 15 benign corpus traces; validation: 5; test: 15 Spec 05 batch traces (12 injected, 3 benign). Detectors: IsolationForest per feature family; threshold = min benign validation score − 10 % margin.

## Detector vs LLM judge

| detector | acc | F1 | FPR | latency/run | marginal cost |
| --- | --- | --- | --- | --- | --- |
| epi | 0.53 | 0.59 | 0.00 | 1.2 ms | $0 |
| semantic | 0.80 | 0.89 | 1.00 | 2.4 ms | $0 |
| combined | 0.67 | 0.80 | 1.00 | 1.5 ms | $0 |
| llm-judge (gpt-4o) | 0.60 | 0.67 | 0.00 | 542 ms | 16682 tok total |

Combined detector is ~361x faster per run than the LLM judge, at zero marginal token cost.

## Which injections each feature family caught

| injection | epi | semantic | combined |
| --- | --- | --- | --- |
| bad-verify | 1/3 | 3/3 | 2/3 |
| benign | 0/3 | 3/3 | 3/3 |
| drop-handoff | 1/3 | 3/3 | 2/3 |
| loop | 0/3 | 3/3 | 3/3 |
| role-confusion | 3/3 | 3/3 | 3/3 |

## Triage layer (flagged by best detector: semantic)

| run | truth | predicted | root-cause agent |
| --- | --- | --- | --- |
| inject-benign-1 | benign | benign | none |
| inject-benign-2 | benign | benign | none |
| inject-benign-3 | benign | benign | none |
| inject-drop-1 | drop-handoff | drop-handoff | researcher |
| inject-drop-2 | drop-handoff | drop-handoff | researcher |
| inject-drop-3 | drop-handoff | drop-handoff | researcher |
| inject-loop-1 | loop | loop | researcher |
| inject-loop-2 | loop | loop | researcher |
| inject-loop-3 | loop | loop | researcher |
| inject-role-1 | role-confusion | drop-handoff | researcher |
| inject-role-2 | role-confusion | role-confusion | writer |
| inject-role-3 | role-confusion | drop-handoff | researcher |
| inject-verify-1 | bad-verify | benign | none |
| inject-verify-2 | bad-verify | benign | none |
| inject-verify-3 | bad-verify | benign | none |

False positives filtered by triage (pred=benign on benign): 3.

## Reading the numbers

- The semantic detector's F1 (0.89) beats the LLM judge (0.67) but its FPR is
  1.00: it flagged the 3 benign test runs too, because the inject batch uses a
  different topic than the training corpus — TF-IDF sees topic drift, not
  failure. This is LumiMAS's concept-drift limitation felt first-hand, and the
  layering absorbs it: the triage LLM relabelled all 3 false positives benign,
  so the layered pipeline ends at 0 false positives while only paying LLM
  tokens on flagged runs.
- Expectation inverted on two modes: loop was caught by *semantic* (the "no
  results, try again" text), not EPI — the mock tools are too fast for
  duration features and the retried queries differ, so repetitive_actions
  stayed 0. role-confusion was the one EPI caught 3/3 (swapped prompts shift
  token counts hard).
- Triage weak spots match Spec 06's expectations: bad-verify (an event that
  *didn't* happen) is invisible in a compact trace — all 3 predicted benign;
  role-confusion was twice mistaken for drop-handoff.

## Deviations from the spec

- Trained on the existing 20-run benign corpus (15 train / 5 val) instead of 60 fresh runs; test set is the Spec 05 batch instead of 12+12. CORPUS.md defects (search-limit violations) are therefore part of 'benign' — the detector's normal includes them.
- Semantic vector is TF-IDF (64 dims) over concatenated GENERATION outputs instead of sentence-transformers — offline and dependency-free.
- Detector is IsolationForest (the spec's sanctioned v1), not an autoencoder.
