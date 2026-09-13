# Agent Observability Lab — From Judges to Telemetry

A hands-on learning lab for AI-agent and multi-agent observability. One minimal
build per landmark paper, all sharing a single tiny instrumented multi-agent app
(Spec 00). The arc: first learn to judge outputs, then judge trajectories, then
categorize failures, then detect them live.

Each spec is deliberately small, written to be handed to Claude Code one file at a
time, and preserves one key lesson from its source paper.

## The specs

| # | File | Paper | Key lesson | Status |
|---|------|-------|-----------|--------|
| 00 | `spec_00_base_system.md` | OTel GenAI conventions / OpenInference | If it isn't a span, you can't judge it — everything downstream consumes these traces | built |
| 01 | `spec_01_geval_judge.md` | G-Eval (Liu et al. 2023) | You can build a custom quality metric in an hour | built |
| 02 | `spec_02_mtbench_pairwise.md` | MT-Bench (Zheng et al. 2023) | Your judge has measurable position bias — and you can mitigate it | built |
| 03 | `spec_03_taubench_passk.md` | τ-bench (Yao et al. 2024) | One run lies; pass^k tells the truth | built |
| 04 | `spec_04_agent_as_judge.md` | Agent-as-a-Judge (Zhuge et al. 2024) | Judges that inspect artifacts beat judges that read transcripts | built |
| 05 | `spec_05_mast_annotation.md` | MAST (Cemri et al. 2025) | You can name failures precisely from traces alone | built |
| 06 | `spec_06_trail_localization.md` | TRAIL (Deshpande et al. 2025) | LLM trace-debugging is hard — measure exactly how hard | built |
| 07 | `spec_07_lumimas_lite.md` | LumiMAS (Solomon et al. 2026) | A 30-second-to-train model catches failures 100x faster than a judge | built |

See `impl_specs/README.md` for the build order actually followed and what is still
pending (judges 01, 02 and 04 have not been evaluated on injected failures).

01–04 form the **judging track**; 05–07 form the **observability track**. After 03 you
can do the two tracks in either order, but do 05 before 06 (06 scores against 05's
annotations).

## Definition of done (whole lab)

You can run one command that: executes N runs of the base app (some with injected
failures), streams traces to Phoenix, flags anomalous runs with the LumiMAS-lite
detector, has an LLM localize + categorize the failure per MAST, and appends
confirmed failures to a regression eval set scored with pass^k. That end-to-end loop
IS the layered pipeline from the final deck slide.

## Working with Claude Code

Do the specs in order (respecting the track note above), one Claude Code session
per spec:

```
Read impl_specs/spec_00_base_system.md and implement it exactly as written.
Create all files and folders as specified. If anything is ambiguous, ask me
before proceeding rather than guessing. Do not start on any other spec.
```

The `data/traces/<run_id>.json` format produced by Spec 00 is the contract for
specs 01 and 04–07. It is versioned: `schema/trace-v1.json`, validated on write
and read by `app/trace_schema.py`. Change it by adding a version, never in place.

## Companion deck

`docs/agent_observability_research_arc.pptx` summarizes the research arc these specs
are built on: judge foundations (MT-Bench, G-Eval) → agent evaluation (τ-bench,
Agent-as-a-Judge) → failure analysis (MAST, TRAIL) → real-time telemetry
detection (LumiMAS).
