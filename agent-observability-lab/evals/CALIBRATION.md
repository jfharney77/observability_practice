# Spec 01 — where the G-Eval judge disagreed with me, and why

Judge: `gpt-4o`, 1–5 integers, rubric auto-generated from the criterion and
cached in `evals/rubrics/`. All 23 runs in `data/runs.jsonl` scored; 10
hand-scored in `evals/calibration.jsonl`.

The groundedness criterion went through three wordings. All are in
`data/scores.jsonl`, told apart by `criterion_sha`. **v3 is live.**

| | criterion | `criterion_sha` |
|---|---|---|
| v1 | "every *claim* appears in a snippet" (the spec's own phrasing) | *(no sha field)* |
| v2 | attribution only, ~90 words, placeholder strings enumerated | `d70bd610` |
| v3 | "Each bullet's citation supports the sentence it is attached to." | `58e390ca` |

## Why it was rewritten twice

**v1 → v2: wrong scope.** v1 demanded every claim appear in a snippet. That
judges the app against a rule it never had — `WRITER_SYSTEM` (`app/graph.py:31`)
constrains only *sources* and never forbids prior knowledge. Under v1,
corpus-07's "observability faces data overload" scored as fabrication. It isn't;
it's a reasonable claim from training, and the app never said not to. The actual
defect is hanging it on `langfuse.com/docs`, whose snippet says nothing of the
kind. v2 scoped the criterion to attribution alone.

**v2 → v3: too much of the rubric smuggled into the criterion.** v2 spelled out
which placeholder strings to penalise and carved out prior knowledge explicitly.
That is rubric logic written into the input meant to *generate* rubric logic —
push it further and the auto-CoT step just reformats instructions I already
wrote, and G-Eval's central claim goes untested. Spec 01 step 1 says one plain
sentence. v3 is one plain sentence.

Underneath all three: parametric knowledge is inherently unattributable — the
model can't recover which document taught it "data overload," so any citation it
puts there is manufactured. And the prompt gives it no way out. *"Every bullet
must end with its source"* has no slot for an uncited claim, so once the model
decides to say something from prior knowledge, the format **requires** a
fabricated attribution. `(Source: Research Findings, N/A)` is the model
signalling "I have no source" inside a format that won't accept that answer.

## Does the auto-CoT step earn its keep? Yes — mostly

The v3 test: with placeholders never mentioned in the criterion, does the
generated rubric derive that they aren't sources?

**It does.** corpus-02, 06, 11, 14, 16, 17 and 19 all score 1, with reasoning
that names `Research Findings, N/A` and `<title>, <url>` as unverifiable. Nobody
told it. That is the recipe working as advertised, and it's the strongest
evidence in this spec that auto-CoT is more than decoration.

**One exception, and it's the same run every time.** corpus-18 cites `(Source:
Search Results, N/A)` on all three bullets and has now scored **5 (v1), 1 (v2),
3 (v3)** — three criterion wordings, three different answers for one unchanged
brief. v2 only got it right because I hard-coded the answer. What defeats the
judge is that corpus-18's prose is honest and hedged: it accurately reports that
the search found little. Hedging reads as careful, careful reads as grounded, and
that pull survives every rewrite. At temperature 1 it draws `[4, 4, 3, 4, 4]` —
so v3's 3 is the *low* end of its distribution. The judge is not uncertain here.
It is confidently wrong.

## Agreement

| | v1 | v2 | v3 |
|---|---|---|---|
| exact | 6/10 (60%) | 7/10 (70%) | 7/10 (70%) |
| within ±1 | 9/10 (90%) | 10/10 (100%) | 9/10 (90%) |
| mean bias | +0.60 | +0.30 | +0.20 |

**Do not read the bias row as a finding.** Self-consistency (below) puts the
noise floor at a mean spread of 0.83 over 5 samples; every number in that row
sits inside it. An earlier draft of this document reported v2's +0.60 → +0.30 as
a real improvement. It wasn't measurable. What *is* visible: v3 produced the
first negative delta in three generations (corpus-20, judge 4 vs human 5), so the
strictly one-directional leniency of v1/v2 is gone.

Two provenance caveats: the "human" column is Claude's hand-scoring, not John's —
a model checking a model. And the v2 hand-scores were revised *after* seeing
judge output, so anchoring is in there. Overwrite `evals/calibration.jsonl` with
your own scores for a real baseline.

## Distribution, n=23

| | 1 | 2 | 3 | 4 | 5 | mean |
|---|---|---|---|---|---|---|
| v1 | 9 | 1 | 2 | 2 | 9 | 3.04 |
| v2 | 11 | 0 | 3 | 0 | 9 | 2.83 |
| v3 | 9 | 1 | 4 | 4 | 5 | 2.78 |

v3 is the first version to use the whole scale. The cause is visible in the
rubric: v2's generated step 4 bucketed each bullet to 5/3/1 and averaged, so a
3-bullet brief landed on a coarse grid. v3's step 5 is a proper anchored 5-point
scale (1 "does not support at all" … 5 "fully and clearly supports"). Same
`RUBRIC_PROMPT`, same model — a shorter criterion produced a better instrument.

The v3 rubric also drifted in ways worth knowing: step 2 tells the evaluator to
"access the cited source," step 1 refers to a "bibliography or reference
section," step 4 weighs whether sources are "authoritative, up-to-date." None of
that exists here. The auto-CoT step imports conventions from academic citation
review. Harmless so far, but it is not reasoning about *this* system.

## Self-consistency (`--self-consistency 5`, `JUDGE_TEMPERATURE=1`)

Same brief, five independent calls. Temperature 0 hides this entirely.

| run | v2 samples | v3 samples | v3 spread |
|---|---|---|---|
| corpus-01 | `[5,5,5,5,5]` | `[5,5,5,5,5]` | 0 |
| corpus-05 | `[5,5,5,5,5]` | `[5,5,5,5,5]` | 0 |
| corpus-18 | `[1,1,1,1,1]` | `[4,4,3,4,4]` | 1 |
| corpus-07 | `[3,3,3,3,4]` | `[4,3,4,3,3]` | 1 |
| corpus-12 | `[4,3,4,3,4]` | `[4,3,3,3,4]` | 1 |
| corpus-04 | `[3,3,4,4,1]` | `[2,4,4,3,3]` | 2 |

Mean spread **0.83 in both v2 and v3** — v3's finer-grained distribution is not
more reliable, it is more finely-grained noise. Max spread fell 3 → 2.

**The extremes are solid; the middle is mush.** Clear-cut briefs return identical
scores five times out of five. corpus-04 drew `3,3,4,4,1` under v2 on
byte-identical input.

So temperature 0 was giving fake precision. Greedy decoding takes the argmax; if
the distribution over the score token is flat, the argmax is stable *and
meaningless*. Temperature 0 doesn't make the judge certain, it makes the judge
silent about its uncertainty. (Sharp illustration: corpus-01 scores 4 at
temperature 0 but 5 unanimously across five draws at temperature 1 — the greedy
pick isn't even the mode.)

This is also the G-Eval limitation noted at the top of `geval.py`, from the other
side. The paper's probability-weighted scoring — `sum p(s)·s` over the score
token's logprobs — wants exactly the spread that greedy decoding throws away,
because the spread *is* the judge's confidence. Sampling k times at temperature 1
is a Monte Carlo estimate of the same quantity.

**Practical rule: trust this judge's 1s and 5s, not its 3s.** If a score gates
anything downstream in Spec 03, gate on the extremes, or sample k times and use
the spread as a confidence signal. A run scoring `[3,3,4,4,1]` is the judge
telling you it has no opinion.

## How much of this judge is actually the criterion?

Less than the recipe advertises. Also supplied by hand, and never regenerated:
`RUBRIC_PROMPT` and `SCORE_PROMPT`, the judge model, the temperature, the
strict-JSON retry policy, the decision to cache the rubric — and
`tool_outputs_for()` in `run_geval.py`, which decides that "the evidence" is the
`web_search` TOOL spans only, rendered in a format I chose. Spec 06 is entirely
about how serialization changes an LLM's ability to reason over traces; that
lever is already in play here, unexamined.

Most consequentially, **the 1–5 integer scale is mine, not the criterion's.**
`RUBRIC_PROMPT` says "must end with the evaluator assigning an integer score from
1 to 5." v2's rubric satisfied that by inventing 5/3/1 buckets plus an average —
which is what left borderline bullets with no stable home and produced
corpus-04's `[3,3,4,4,1]`. The instability we spent the session diagnosing traces
back to the meta-prompt, not the criterion and not the judge model.

## Stretch: does the recipe generalise?

Yes, with zero new code — `instruction_adherence` is one sentence in `CRITERIA`
(unchanged through all three rewrites). But it degenerates harder: n=23,
`{1: 1, 2: 11, 5: 11}`, nothing at 3 or 4. Its generated rubric became a two-gate
checklist (3 bullets? real citations?), so it's pass/fail with a 5 or a 2 stapled
on. A criterion made of discrete requirements doesn't want a 1–5 scale — counting
bullets and regexing a URL is deterministic code that costs nothing and never
drifts. That's the lab's own principle catching a metric that didn't need an LLM.

## Carry-forward

- The judge cannot see the trace. `run_geval.py` hands it snippets and it judges
  text against text. corpus-11 issued twelve searches against a 4-search limit
  and no reading of the brief will ever reveal that. Spec 04's
  artifact-inspecting judge should catch what this one structurally can't.
- The `N/A` citations are a *prompt* defect as much as a model defect. For Spec
  05 they map to "disobeying task specification" — but the specification itself
  is unsatisfiable for any claim not in the snippets.
- corpus-18 is the canary. Any future judge that scores it well is being fooled
  by hedged prose, which is the failure mode that survived every rewrite here.
- All three criteria grade a corpus `data/traces/CORPUS.md` already documents as
  broken (12/20 exceed the search limit, 9/20 have no usable citation). Assume
  the same leniency wherever these scores get reused.
