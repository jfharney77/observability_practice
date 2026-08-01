# MAST — the 14 failure modes (Cemri et al., 2025, arXiv 2503.13657)

Three categories, fourteen modes. One line each; the mode ids below are the
values used in `data/annotations.jsonl` (`mast_mode` field).

## Specification issues (system design)

- `1.1 disobey-task-spec` — agent violates an explicit constraint of the task it was given.
- `1.2 disobey-role-spec` — agent acts outside its assigned role (e.g. planner writes the final answer).
- `1.3 step-repetition` — agent repeats the same step/tool call without progress.
- `1.4 loss-of-conversation-history` — earlier context is dropped and decisions restart from scratch.
- `1.5 unaware-of-termination-conditions` — agent keeps going (or stops) against its stop conditions.

## Inter-agent misalignment (coordination)

- `2.1 conversation-reset` — dialogue between agents restarts, discarding progress.
- `2.2 fail-to-ask-for-clarification` — agent proceeds on ambiguous/missing info instead of asking.
- `2.3 task-derailment` — the collective drifts to a different task than the one asked.
- `2.4 information-withholding` — an agent holds (or loses) information a downstream agent needs.
- `2.5 ignored-other-agent` — output/objection of another agent is disregarded.
- `2.6 reasoning-action-mismatch` — stated reasoning and the action actually taken diverge.

## Task verification (quality control)

- `3.1 premature-termination` — the system ends before the deliverable is complete.
- `3.2 no-or-incomplete-verification` — output is never (fully) checked against requirements.
- `3.3 incorrect-verification` — a check runs but approves something wrong (or claims a check that never ran).

Mapping for our four injections: drop-handoff → `2.4`; role-confusion → `1.2`;
loop → `1.3`; bad-verify → `3.3`. Benign-run organic defects (e.g. the
Researcher exceeding its 4-search limit) are typically `1.1`.
