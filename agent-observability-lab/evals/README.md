# evals/

Judges and harnesses for specs 01–04. This page carries the standing calibration
record for the Spec 01 G-Eval judge. The reasoning behind the numbers is in
`CALIBRATION.md`; discrimination against labeled failures is in
`DISCRIMINATION.md`.

## G-Eval groundedness: current calibration

Recorded 2026-09-13T19:28:51Z by the command below. Record:
`evals/calibration/20260913T192851Z/`.

| | |
|---|---|
| Judge model | `gpt-4o`, temperature 0, no seed (`geval.py` sends none) |
| Criterion | "Each bullet's citation supports the sentence it is attached to." (`58e390ca`) |
| Labeled set | `evals/calibration.jsonl`, 10 hand-scored corpus runs |
| Exact agreement | 7/10 |
| Within ±1 | 9/10 |
| Cohen's κ (nominal) | 0.58 |
| Cohen's κ (quadratic) | 0.88 |
| Mean bias (judge − human) | +0.20 |

Reliability curve (for runs the judge gave each score, what the human gave):

| judge score | runs | mean human | exact |
|---|---|---|---|
| 1 | 4 | 1.00 | 4/4 |
| 2 | 0 | — | — |
| 3 | 2 | 1.50 | 0/2 |
| 4 | 3 | 4.33 | 2/3 |
| 5 | 1 | 5.00 | 1/1 |

The judge is trustworthy at 1 and 5, and a 3 means nothing: both runs it scored
3 were human-scored 1 or 2. That matches the self-consistency finding in
`CALIBRATION.md`.

Caveats that belong next to the number: n=10. The "human" labels were written by
Claude, not by a person, and the earlier v2 labels were revised after seeing
judge output. Replace `calibration.jsonl` with your own scores for a real
baseline; the labeled-set hash in the record will change, which is the point.

### Reproduce

From `agent-observability-lab/`, no API calls (it compares scores already in
`data/scores.jsonl`):

```bash
python -m evals.run_geval --calibrate                 # prints + writes evals/calibration/<UTC>/
python -m evals.run_geval --calibrate --no-record     # prints only
```

Each run writes `evals/calibration/<UTC>/` with `record.json` (criterion, model,
temperature, seed, labeled-set SHA-256, git commit, n, exact, ±1, κ, quadratic κ,
bias, reliability curve, per-run rows), `rubric.json` (the cached auto-CoT rubric
that produced the scores), and `reliability_curve.csv`. It also appends a line
to `evals/calibration/history.jsonl` and regenerates the table below.

### When to re-run

Whenever the rubric, the criterion wording, the judge model, or the labeled set
changes. Changing the rubric or model means re-scoring first (paid):

```bash
python -m evals.run_geval --metric groundedness [--regenerate-rubric]
python -m evals.run_geval --calibrate
```

`run_geval` prints a warning when the live criterion or `JUDGE_MODEL` differs
from the last calibration record. Never delete old record directories; the
history is how drift becomes visible.

### History

<!-- calibration-history:begin -->
| UTC | metric | criterion | judge model | temp | n | exact | ±1 | κ | κ (quadratic) | bias | labeled set | record |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-09-13T19:28:51+00:00 | groundedness | `58e390ca` | gpt-4o | 0.0 | 10 | 7/10 | 9/10 | 0.58 | 0.88 | +0.20 | `fd90ccfd901a` | `calibration/20260913T192851Z/` |
<!-- calibration-history:end -->

Earlier agreement numbers (v1 and v2 criterion wordings, measured before records
existed) are in `CALIBRATION.md` under "Agreement". They have no stored record.
