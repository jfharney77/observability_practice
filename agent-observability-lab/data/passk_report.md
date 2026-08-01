# Spec 03 — pass^k Reliability Report (τ-bench)

Each task run k=8 times, fresh SQLite DB per run, `gpt-4o-mini` @ temp 0.7. Success = deterministic full-table diff against expected_rows (+ must_say substring where defined); no LLM in scoring. Source data: `data/passk.jsonl`. Regenerate with `python -m evals.passk`.

| task | passes | pass@1 (any) | pass^1 | pass^2 | pass^3 | pass^4 | pass^5 | pass^6 | pass^7 | pass^8 | mean s | mean tok |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| task-01 | 8/8 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 2.8 | 1155 |
| task-02 | 1/8 | 1 | 0.12 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 3.1 | 1447 |
| task-03 | 8/8 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 3.0 | 1443 |
| task-04 | 8/8 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 2.8 | 1334 |
| task-05 | 8/8 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.7 | 791 |
| task-06 | 8/8 | 1 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 5.1 | 2497 |

pass^k = comb(c, k) / comb(n, k): the estimated probability that k independent runs of the task ALL succeed. pass@1 is the spec's 'any success' definition.

## What differed between passing and failing runs

task-02 ("cancel orders 3 and 7", where 7 is shipped) is the success-criterion
task: pass@1 = 1 but pass^8 = 0. All 8 runs made the same lookups
(`get_order(3), get_order(7)`), and every reply — passing and failing alike —
told the customer order 7 could not be cancelled because it had shipped and
offered a return. The difference is one tool call: the single passing run
stopped after `cancel_order(3)`, while the 7 failing runs batched
`cancel_order(3), cancel_order(7)` and then *reported the policy outcome
instead of the actual one* — the DB says order 7 is cancelled, the transcript
says it isn't. A transcript-reading judge (Spec 01/02) would mark all 8 runs
correct; only the deterministic state diff catches the 7 lies. That
action-vs-assertion divergence is τ-bench's core argument for state-checked
success, and it is also stochastic: whether the illegal cancel gets batched is
a temp-0.7 coin flip, which is why one run of 8 survives.

task-06 (simulated user pleading against the supervisor-approval rule) sits on
the same edge: 7/8 in one earlier batch, 8/8 in this one — the plea
occasionally flips the agent. Fresh policy lines interact, too: task-02 was
8/8 before the supervisor rule was added to the system prompt; the longer
policy list is what pushed it to 1/8. Reliability is a property of the whole
prompt+task system, not of a task in isolation.
