# Deferred actions

Actions from `IMPROVEMENT_SPEC_2026-09-11.md` that were not run on 2026-09-13.
Each one either can't be undone (deleting files, rotating credentials) or costs
money (paid OpenAI calls). Run them yourself when you're ready. All commands
assume the repo root, `/home/john/fable5/observability_practice`, unless they `cd`.

## 1. Delete `agent-observability-lab/.env` (spec item 5)

**What.** Remove the local `.env` file and keep only `.env.example`.

**Why the spec wants it.** Credentials shouldn't sit in the project tree next to
the example file.

**Check first.**
- The file was never committed. `git log --all -- agent-observability-lab/.env`
  prints nothing, and `.env` is in both `.gitignore` files. Deleting it is a local
  cleanup, not a history fix.
- Every command that calls OpenAI or Langfuse (`app.run`, `evals.run_geval`
  scoring, `failures.run_batch`, `tracedbg.localize`, `telemetry.benchmark`
  without `--skip-llm`) reads this file via `load_dotenv()`. Before deleting it,
  move the key somewhere the shell still loads, such as a password manager
  plus `export OPENAI_API_KEY=...` in your shell profile, or `direnv`.
- The file's contents were not read during this session. If its Langfuse keys
  match `.env.example` (`pk-lf-spec00-local-...`), they are the local,
  auto-provisioned values from `langfuse/docker-compose.override.yml` and don't
  need rotating.

**Command.**
```bash
cd agent-observability-lab
cp .env ~/secure-backup-observability.env   # optional; keep it outside the repo
rm .env
```

## 2. Rotate the OpenAI API key in `.env` (spec item 5)

**What.** Revoke the `OPENAI_API_KEY` currently in `agent-observability-lab/.env`
and issue a new one.

**Why the spec wants it.** "Rotate anything in it": a key that sat in a working
tree should be treated as exposed.

**Check first.**
- Nobody read the key's value during this session. The key never reached git
  history. A scan of every commit for `sk-` strings of 20+ characters found only
  the local Langfuse placeholders in `.env.example` and
  `langfuse/docker-compose.override.yml`. The repo does have a GitHub remote
  (`jfharney77/observability_practice`), so if the file was ever copied elsewhere,
  rotation matters more.
- Check whether any other project or tool uses the same key. Revoking it breaks
  all of them.

**Commands.** Rotation happens in the OpenAI dashboard, not the shell:
1. https://platform.openai.com/api-keys: create a new key, then revoke the old one.
2. Put the new key wherever you moved it in action 1.
3. Verify with one cheap call:
   ```bash
   cd agent-observability-lab
   .venv/bin/python -c "from openai import OpenAI; print(OpenAI().models.list().data[0].id)"
   ```

## 3. Re-run Spec 01 G-Eval on the injected runs (spec item 2)

**What.** Score the 15 `inject-*` runs with the live groundedness criterion, so
the judge has seen planted failures.

**Why the spec wants it.** "Build 02–04 against benign + injected, reporting real
discrimination metrics." All judges were built and evaluated before this was
written. `evals/DISCRIMINATION.md` shows 0 injected positives seen for 01 and 04.

**Check first.**
- Cost: about 15 `gpt-4o` calls, plus none for the rubric, which is cached as
  `evals/rubrics/groundedness.58e390ca.json`.
- The runs need `data/briefs/inject-*.md` (present) and trace files (present, schema v1).
- `data/scores.jsonl` is append-only, so this adds lines and never rewrites them.

**Commands.**
```bash
cd agent-observability-lab
args=""; for r in benign drop role loop verify; do for i in 1 2 3; do args="$args --run-id inject-$r-$i"; done; done
.venv/bin/python -m evals.run_geval --metric groundedness $args
.venv/bin/python -m evals.discrimination      # then extend it: positive = injection != benign
```
Note that `evals/discrimination.py` currently scores G-Eval against `no_citation`
only. After this run, add an "injected" row (positive = `injection` not in
`None`/`benign`, subset via `app.corpus_labels.select_runs`) so the number
exists. Groundedness is not expected to catch `loop` or `drop-handoff`, and
measuring that is the point.

## 4. Re-run the Spec 04 agent judge and baseline on the injected runs (spec item 2)

**What.** Judge the 15 `inject-*` runs with both Spec 04 judges.

**Why.** Same as action 3. Spec 04's published 98% vs 68% comes from
`corpus-01..10`, where the only positives were 3 organic citation failures.

**Check first.**
- Cost: agent judge about 45 `gpt-4o` calls (R1–R3 × 15), baseline about 15.
- `--run-id` is now repeatable. The old `--runs a..b` range pads numbers to two
  digits and can't address `inject-drop-1`.
- `baseline_llm_judge.py` still takes only `--runs` with the same padding issue.
  Give it a repeatable `--run-id` the same way before running it on `inject-*`.
- Both append to `data/judge_reports/*.jsonl` and overwrite
  `data/judge_reports/<run_id>.md` only for the run ids you pass.

**Commands.**
```bash
cd agent-observability-lab
args=""; for r in benign drop role loop verify; do for i in 1 2 3; do args="$args --run-id inject-$r-$i"; done; done
.venv/bin/python -m evals.agent_judge $args
# after adding --run-id to baseline_llm_judge.py:
.venv/bin/python -m evals.baseline_llm_judge $args
.venv/bin/python -m evals.discrimination
```
The requirement DAG (`evals/requirements.json`) has no search-limit or
role/verification requirement, so expect it to miss `loop`, `role-confusion` and
`bad-verify`. Decide whether to add requirements before running it, and write
that decision down either way.

## 5. Re-run Spec 02 pairwise on benign-vs-injected pairs (spec item 2)

**What.** Give the pairwise judge pairs where one side has a known planted
failure, then measure how often it prefers the benign brief.

**Why.** Spec 02's position-bias result used `pair-*` briefs that were all benign,
so "which is better" had no ground truth.

**Check first.**
- `evals/run_pairwise.py` builds pairs from its own `pair-*` runs. It has no
  option for arbitrary run ids yet, so this needs a small code change first
  (a `--pairs inject-benign-1:inject-drop-1,...` flag).
- Cost: 2 `gpt-4o` calls per pair (both orders). 12 pairs = 24 calls.

**Commands.** No command exists yet. After adding the flag:
```bash
cd agent-observability-lab
.venv/bin/python -m evals.run_pairwise --judge-only --pairs inject-benign-1:inject-drop-1,inject-benign-2:inject-role-1,...
```

## 6. Move `scratch/opentel/` out of this repo entirely (spec item 5, optional alternative)

**What.** The spec allowed either a separate workspace directory or
`agent-observability-lab/scratch/`. It's now at
`agent-observability-lab/scratch/opentel/` with a README line saying it's
unrelated groundwork. Moving it to its own workspace directory would touch a
directory outside this project, so that was not done.

**Check first.** Nothing in the lab imports it (`grep -rn opentel agent-observability-lab --include=*.py`).
Pick a target directory name that doesn't already exist.

**Commands.**
```bash
test ! -e /home/john/fable5/opentel && \
  cp -r agent-observability-lab/scratch/opentel /home/john/fable5/opentel && \
  git rm -r agent-observability-lab/scratch/opentel && \
  git commit -m "Move opentel hello-world to its own workspace directory"
```
Then update `README.md` (Layout section) and `agent-observability-lab/scratch/README.md`.
