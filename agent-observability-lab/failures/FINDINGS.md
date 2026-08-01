# Spec 05 — Findings from annotating 15 traces

Batch: 3 benign + 3× each injection (`python -m failures.run_batch`), traces in
`data/traces/inject-*.json`, 19 annotations in `data/annotations.jsonl`
(12 injected findings, 5 organic search-limit violations, 2 explicit "none").

## Visible from telemetry alone (no text reading needed)

- **loop / `1.3 step-repetition`** — jumps out of the span table: 5 `web_search`
  TOOL spans instead of ≤4, and 4 consecutive ones with byte-identical output.
  A repeat-count or unique-output counter finds this with zero semantics.
- **`1.1 disobey-task-spec` (search-limit)** — pure arithmetic: count
  `web_search` spans per run, compare to 4. Caught it in a benign run
  (inject-benign-1) and a role run (inject-role-3) where it was NOT injected —
  the spec predicted we'd catch one failure we didn't inject; we caught two.
- **drop-handoff / `2.4`, partially** — the researcher chain's output field is
  exactly 100 chars; a length histogram over handoff fields flags it as an
  outlier without reading a word. *Why* it's a failure still needs text.

## Required reading the text

- **role-confusion / `1.2 disobey-role-spec`** — span counts, durations, and
  tokens all look nominal (planner used 258 tokens vs ~195 benign, nowhere near
  an alarm). Only reading the planner's output reveals it produced a finished,
  cited 3-bullet brief instead of research questions.
- **bad-verify / `3.3 incorrect-verification`** — completely invisible in
  telemetry: same span tree, similar durations and tokens as benign. The failure
  exists only as a false premise in the writer's system prompt and the resulting
  unhedged claims. You must read the GENERATION input to find it.

## Notes

- This split previews LumiMAS (Spec 07): loop and search-limit are EPI-feature
  territory; role-confusion and bad-verify are semantic-detector territory;
  drop-handoff sits in between (a length feature catches it, a human confirms it).
- All annotations use full span_ids from the trace files; benign runs with no
  failure get an explicit `"mast_mode": "none"` row — being able to say "no
  failure" is part of the exercise.
