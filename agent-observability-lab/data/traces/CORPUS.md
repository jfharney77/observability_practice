# Benign corpus — 20 runs (`corpus-01` … `corpus-20`)

Generated 2026-07-20 with Spec 00 as implemented (Langfuse backend).

```bash
python -m app.run --topic "multi-agent observability" --run-id corpus --n 20
python -m app.export_traces --all
```

Every run used the **same topic** ("multi-agent observability"), the same prompts,
the same fixtures, and `gpt-4o-mini` at `temperature=0.7`. Artifacts per run:
`data/briefs/corpus-NN.md`, a line in `data/runs.jsonl`, and
`data/traces/corpus-NN.json` (the spec 05–07 contract format).

Cost: 89,391 tokens total, ~3.5 minutes wall clock.

## What "benign" means here

Benign = **no failure was deliberately injected**. That is the whole definition,
and it is a statement about provenance, not about quality.

These 20 runs are the control group: the app running as written, with none of
Spec 05's four injection hooks (`drop-handoff`, `role-confusion`, `loop`,
`bad-verify`) applied, and no tampering with `app/` code. Spec 07 trains its
anomaly detector on runs like these, on the assumption that they describe
"normal." Spec 06 scores localization against traces whose failures are known
because they were planted.

**Benign does not mean correct.** See the defects section — the majority of these
runs violate their own instructions, and nearly half produce briefs with no usable
citations. That is exactly why the distinction matters: the detector's notion of
normal is inherited from this corpus, warts included.

## Aggregate statistics

| Metric | Min | Median | Max | Mean |
|---|---|---|---|---|
| `web_search` calls | 3 | 6 | 12 | 5.5 |
| Spans per trace | 14 | 16.5 | 24 | 16.9 |
| Total tokens | 2,919 | 4,349 | 9,118 | 4,470 |
| Wall time (s) | 6.4 | 10.3 | 19.6 | 10.9 |
| URLs in brief | 0 | 2.5 | 3 | 1.6 |

Structural shape is fixed: every trace is root → `planner` → `researcher` →
`writer`, with the researcher's tool loop accounting for all the variance. All
20 briefs have exactly 3 bullets.

## Known defects in the corpus

Identical input, 20 samples, and the behavior is not close to uniform.

**1. Search-limit violations — 12 of 20 runs.** The Researcher system prompt says
"one query at a time, at most 4 searches total." Twelve runs exceeded four;
`corpus-11` issued twelve. The model treats a soft prompt constraint as a
suggestion, and nothing in the app enforces it. Only the trace records this.

**2. Missing or fabricated citations — 9 of 20 runs.** The Writer prompt requires
every bullet to end with `(Source: <title>, <url>)` using only sources from the
findings. Nine briefs contain no URL at all, in two flavors:

- *Invented placeholder sources* (6 runs: 02, 03, 06, 11, 17, 18) — citations
  like `(Source: Research Findings, N/A)` or `(Source: Search Results, N/A)`.
  No such source exists anywhere in the fixtures.
- *Literal template leakage* (3 runs: 14, 16, 19) — the model emitted the prompt's
  own placeholder text, e.g. `(Source: <title>, <url>)`, unsubstituted.

No run fabricated a *plausible-looking* URL; failures are all of the "gave up on
citing" kind rather than the "hallucinated a real-seeming source" kind.

**3. Wide performance envelope.** A 3× spread in tokens (2,919–9,118) and 2×
in spans (14–24) on identical input, driven entirely by how many times the
researcher chose to search.

## Why this matters downstream

- **Spec 03 (pass^k).** This corpus is the empirical version of "one run lies."
  Judging the app on `corpus-01` alone (3 searches, 3 valid citations) would say
  it obeys its limits and cites properly. Across 20 runs it usually does neither.
- **Spec 07 (anomaly detection).** The detector learns its normal envelope from
  this data. Because benign runs already span 3–12 searches, an injected `loop`
  failure has to be dramatic to stand out. Decide deliberately whether to tighten
  the app first or accept a noisy baseline — do not discover this as a mystery.
- **Spec 01 / 04 (judging).** A text-only judge and a trace-inspecting judge would
  disagree on most of these runs: the briefs read fine, and the traces show the
  spec violations. That disagreement is Spec 04's thesis.
- **Spec 05 (MAST).** The naturally-occurring defects above map onto MAST
  categories (disobeying task specification; verification failures) without any
  injection needed.

## Decision: keep the corpus, label the defects (2026-09-13)

Both defects are **kept and labeled**, not regenerated away. Reasons: specs
02–07 have already produced results against these exact files, the defects are
real specimens Spec 05 annotates as organic `1.1 disobey-task-spec` failures, and
regenerating with the limit enforced would change `app/` (Spec 00's contract)
rather than record what the app as written does. A regenerated corpus, if one is
ever made, goes in a new directory; the current files become `corpus-v1`.

Labels live in `data/run_labels.jsonl`, one row per trace, rebuilt
deterministically (no LLM) by:

```bash
python -m app.corpus_labels            # rewrite
python -m app.corpus_labels --check    # fail if stale
```

| label | rule | corpus count |
|---|---|---|
| `search_limit_violated` | more than 4 `web_search` TOOL spans | 12 / 20 |
| `no_citation` | brief contains no URL | 9 / 20 |
| neither (`clean` subset) | | **2 / 20** (`corpus-01`, `corpus-08`) |

Named subsets (`app.corpus_labels.SUBSETS`): `all`, `clean`, `search_limit_ok`,
`cited`, `search_limit_violated`, `no_citation`. Code that selects corpus runs
calls `select_runs(run_ids, subset)`; there is no default subset, and runs
missing from the label file raise instead of passing through.

### Subset each spec uses

| Spec | Uses corpus runs for | Subset | Why |
|---|---|---|---|
| 01 G-Eval | scoring + calibration | `all` | The judge is graded on defective briefs on purpose; `no_citation` runs are the score-1 anchors. |
| 02 pairwise | — | n/a | Uses its own `pair-*` runs, not the corpus. |
| 03 pass^k | — | n/a | Uses `evals/tasks/` and the orders agent. |
| 04 agent-as-judge | judging `corpus-01..10` | `all` | Its thesis is catching the trace-only violations; filtering them out removes the signal. |
| 05 MAST | — | n/a | Annotates `inject-*`; organic violations are labeled `1.1`. |
| 06 TRAIL | — | n/a | Scores `inject-*` against Spec 05 annotations. |
| 07 LumiMAS-lite | **training** the detector's "normal" | `all` (`telemetry/benchmark.py` `CORPUS_SUBSET`) | `clean` has 2 runs, too few to fit. Declared, printed, and written into `SHOWDOWN.md`. |

Measured effect of the Spec 07 choice (`python -m telemetry.benchmark --skip-llm
--corpus-subset <s>`, same 15-run test set, 2026-09-13):

| subset | train/val | epi F1 | semantic F1 | combined F1 |
|---|---|---|---|---|
| `all` | 15/5 | 0.59 | 0.89 | 0.80 |
| `search_limit_ok` | 6/2 | 0.00 | 0.89 | 0.89 |
| `cited` | 8/3 | 0.76 | 0.73 | 0.76 |
| `clean` | 2 runs | refused (too few) | | |

Any new spec that trains, judges, or calibrates on corpus runs must add a row
here and pass its subset through `select_runs`.

## Related runs (not part of the corpus)

| Run | Topic | Note |
|---|---|---|
| `demo-1` | multi-agent observability | First run. Cites `General Research Findings, N/A`. |
| `demo-1b` | multi-agent observability | Repeat of demo-1 — pure temperature variance. |
| `demo-2` | medieval castle architecture | **Fixture miss.** All queries fall through to the generic `default` snippets; the researcher issued 9 near-duplicate rephrasings across 3 rounds. Naturally-occurring loop + spec-violation specimen — keep as ground truth for Spec 05. |
