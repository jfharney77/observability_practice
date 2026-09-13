# Improvement Spec — observability_practice
**Date:** 2026-09-11

A learning lab for AI-agent observability: eight implementation specs, each a minimal build
reproducing one landmark paper's lesson, sharing one instrumented 3-agent LangGraph app
(Planner → Researcher → Writer). Specs 00 and 01 built (`app/`, `evals/`); 02–07 exist only
as specs. A benign corpus of 20 runs exists, with documented defects. Plus `opentel/`, an
OpenTelemetry hello-world.

## 1. Fix or formally accept the corpus's known defects

**Problem.** `data/traces/CORPUS.md` documents that 12 of 20 runs exceed the 4-search limit
and 9 of 20 have no usable citation — and that "benign" means no injected failure, not
correct. Six unbuilt specs will all train, judge, or calibrate against this corpus. Building
on a corpus that's 60% off-policy means every downstream result carries an asterisk nobody
will remember.

**Do.**
- Decide per defect: regenerate the corpus with the limit enforced, or keep it and treat the
  violations as a labeled subset.
- If regenerating, keep the old corpus as `corpus-v1/` and record why it was replaced.
- If keeping, add per-run labels (`search_limit_violated`, `no_citation`) so any spec can
  filter, and require each spec to state which subset it uses.

**Done when.** No spec can silently train on runs that violate its own premise.

## 2. Build spec 05 (failure injection) next, out of order

**Problem.** The build order implies 02 → 03 → 04 (pairwise judge, pass^k, agent-judge)
before 05–07. But 02–04 are all evaluators, and evaluating anything requires known-bad
examples. Right now the only corpus is benign-ish, so a judge built next has nothing but
near-identical runs to discriminate between — its measured accuracy will be meaningless.

**Do.**
- Implement spec 05's failure injection first, producing a labeled corpus with known failure
  types at known rates (the `sim_digrading` project next door already has a MAST-based
  injector worth borrowing from).
- Then build 02–04 against benign + injected, reporting real discrimination metrics.
- Note the reordering and the reason in `impl_specs/README` so the deviation is deliberate.

**Done when.** There is a labeled corpus with positives before the first judge is evaluated.

## 3. Make the trace schema a versioned contract

**Problem.** Spec 00 exports traces to "a normalized span schema" in `data/traces/`, and all
seven remaining specs consume it. The schema is the load-bearing interface of the entire lab,
and it's defined by whatever the exporter currently writes.

**Do.**
- Write it down: a JSON Schema in `schema/trace-v1.json` plus a `schema_version` in every
  trace file.
- Validate on write and on read; reject unknown versions with a clear message.
- Add a fixture trace per version under `tests/fixtures/` and a test that every consumer loads
  each supported version.

**Done when.** Changing the exporter either bumps the version or fails validation.

## 4. Give the G-Eval judge a calibration record

**Problem.** Spec 01 is a G-Eval style judge with auto-CoT rubric generation and a calibration
harness — the harness exists, but there's no standing record of what it produced. A judge
whose agreement with human labels was measured once, informally, is a judge nobody should
trust six weeks later.

**Do.**
- Have the calibration harness write `evals/calibration/<UTC>/`: rubric text, model, seed,
  labeled set hash, agreement (kappa), and the reliability curve.
- Put the current numbers in `evals/README.md` with the reproduce command.
- Re-run and append whenever the rubric or the model changes; keep the history so drift is
  visible.

**Done when.** The judge's agreement number has a date, a model, and a command next to it.

## 5. Cut `opentel/` loose and tighten the root

**Problem.** `opentel/` is an unrelated OpenTelemetry hello-world sharing the repo with the
lab, `.env` sits in `agent-observability-lab/` next to `.env.example`, `trace1.png` and a
`.pptx` are at that level too, and the README has to open with a "be aware before diving in"
status warning because structure doesn't carry it.

**Do.**
- Move `opentel/` to its own directory in the workspace, or into `agent-observability-lab/
  scratch/` with a line saying it's unrelated groundwork.
- Remove `.env` from the tree (keep `.env.example`), rotate anything in it.
- Move the deck and screenshots to `docs/`.
- Replace the prose status warning with a spec status table (`built` / `next` / `spec-only`)
  at the top of the README — the same one `deepresearch` needs.

**Done when.** The README opens with a status table instead of an apology.
