# Spec 03 — pass^k Reliability Harness with State-Checked Success (τ-bench)

**Paper:** τ-bench (Yao et al., 2024, arXiv 2406.12045).
**Builds on:** Spec 00 (adds a stateful task variant).
**Time budget:** ~half a day.

## Goal
Reproduce τ-bench's two big ideas at toy scale: (1) success judged by a
**deterministic check of final state**, not by reading transcripts; (2) **pass^k** —
does the agent succeed in ALL k independent runs of the same task?

## Keep it simple
- Add ONE stateful tool domain to the base app: a SQLite "orders" table
  (order_id, item, qty, status) seeded with 10 rows.
- Tools: `get_order(id)`, `update_order(id, field, value)`, `cancel_order(id)`.
- 5 tasks with policy, e.g.: "Cancel order 7 — but policy: orders with status
  'shipped' must not be cancelled, offer a return instead." Each task file defines
  the initial DB seed and the **expected final DB state** (plus, optionally, a
  substring the agent must convey to the user).
- No simulated multi-turn user in v1 — the task text plays the user.

## Components
1. `evals/tasks/*.json` — {task_id, prompt, seed_rows, expected_rows, must_say}.
2. `evals/state_check.py` — resets DB from seed, runs the agent, diffs final DB
   against expected_rows → pass/fail. No LLM anywhere in scoring.
3. `evals/passk.py` — runs each task k=8 times (fresh DB each time); reports per
   task: pass@1 (any success), pass^k for k=1..8, plus mean wall time and tokens.
   Output: `data/passk_report.md` with a small table.

## Steps
1. Build the DB + tools; verify manually.
2. Write the 5 tasks incl. one policy-trap task and one multi-step task.
3. Implement the state checker; unit-test it with a hand-crafted good/bad final DB.
4. Run the pass^k harness (40 runs total). Keep temperature at your normal setting —
   the variance IS the experiment.

## Success criteria
- A report where pass^8 < pass@1 for at least one task (it will be), with one
  paragraph on what differed between passing and failing runs (open two traces in
  Phoenix and compare — this previews Spec 06).

## Stretch
- Add a simulated user: a second LLM role-playing a customer who withholds the
  order ID until asked. Watch pass^k drop further.
