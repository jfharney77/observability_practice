# Spec 06 — TRAIL-Style Error Localization Results

Judge: `gpt-4o` @ temp 0, taxonomy = the 14 MAST modes
(`failures/mast_taxonomy.md`), 15 annotated traces (3 benign + 3 × 4
injections) × 3 serializations = 45 calls. Ground truth:
`data/annotations.jsonl` (17 failure annotations). Predictions:
`data/predictions/<strategy>/`. Regenerate: `python -m tracedbg.localize`
then `python -m tracedbg.score`.

## Metrics

| strategy | mean tokens/trace | precision | recall | category F1 | localization | joint accuracy |
| --- | --- | --- | --- | --- | --- | --- |
| RAW | 9,289 | 0.87 | 0.76 | **0.81** | 0.23 | 0.18 |
| COMPACT | 1,064 | 0.81 | 0.76 | 0.79 | 0.23 | 0.18 |
| HIERARCHICAL | 1,077 | 0.72 | 0.76 | 0.74 | **0.31** | **0.24** |

Localization = span_id exact match among category-correct predictions.
Joint = category AND span both right, over all 17 annotated failures —
TRAIL's headline metric.

## Serialization impact

The practical lesson holds: **how you serialize the trace moves the numbers
more than prompt wording does** — the prompt was identical across all 45
calls, yet joint accuracy ranges 0.18 → 0.24 and precision 0.72 → 0.87 purely
from the serialization. RAW's extra 8k tokens/trace buys slightly better
category precision but *no* better localization; HIERARCHICAL's indentation
(structure over verbatim detail) is what helps the judge point at the right
span. COMPACT is the efficiency winner: ~1/9th of RAW's tokens for 2 points
of F1 — which is why Spec 07 reuses it for triage.

## Misses

Every strategy missed the same thing: all 4 `1.1 disobey-task-spec`
annotations (the organic 5th-web-search violations in otherwise-nominal runs
— the researcher's own 4-search limit lives in its system prompt, which is
*inside span inputs*, so counting violations requires cross-span arithmetic
the judge never does). Category recall on the four *injected* modes
(2.4 drop-handoff, 1.2 role-confusion, 1.3 loop, 3.3 bad-verify) was 13/13
at the category level across strategies. This mirrors TRAIL's finding that
context/constraint failures score near zero while overt failures are found.

## Why joint accuracy ≫ TRAIL's 11% is not a contradiction

Our traces are ~30 spans and ~1k compact tokens (TRAIL's GAIA traces average
orders of magnitude longer); our taxonomy is 14 modes vs TRAIL's 21
fine-grained categories; and 13 of 17 ground-truth failures are *injected* —
loud, single-span, unambiguous — where TRAIL's are organic. Easier haystack,
bigger needles, fewer labels: 0.18–0.24 joint here is consistent with 11%
there, not better judging.
