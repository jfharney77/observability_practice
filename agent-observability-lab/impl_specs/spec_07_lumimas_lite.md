# Spec 07 — LumiMAS-Lite: Telemetry Anomaly Detection + LLM Triage

**Paper:** LumiMAS (Solomon et al., AAMAS 2026, arXiv 2508.12412).
**Builds on:** Spec 00 (traces) + Spec 05 (injected failures = labeled anomalies).
**Time budget:** ~half a day.

## Goal
Reproduce the paper's central result at toy scale: a tiny model trained only on
BENIGN telemetry detects injected failures in milliseconds at zero token cost —
then an LLM classification step explains only what fires. Race it against an
LLM judge on speed, cost, and F1.

## Keep it simple
- Per-RUN feature vectors (not per-event sequences): skip the LSTM. Use a plain
  autoencoder (sklearn MLPRegressor trained to reconstruct its input) or even
  IsolationForest for v1 — the layering lesson survives the simplification.
- ~12 EPI features from the paper's Appendix B, computable from your trace JSON:
  total_duration, n_llm_calls, n_tool_calls, tool_failures, unique_tools,
  avg/max_prompt_tokens, avg/max_completion_tokens, avg/max_output_length,
  repetitive_actions (consecutive same tool+same input), max_time_gap.
- Semantic detector v1 = embed each agent's final output with
  sentence-transformers/all-MiniLM-L6-v2, mean-pool per run; same detector class.

## Components
1. `telemetry/features.py` — trace JSON → EPI vector; trace JSON → semantic vector.
2. `telemetry/detector.py` — fit on benign runs; score = reconstruction error (or
   IsolationForest score); threshold = max benign validation error × 1.1.
3. `telemetry/classify.py` — LumiMAS's explanation layer: for flagged runs only,
   one LLM call with the compact trace (Spec 06's COMPACT serializer) →
   {label: benign|drop-handoff|role-confusion|loop|bad-verify, root_cause_agent,
   one-line explanation}. "Benign" is a valid label — it filters false positives.
4. `telemetry/benchmark.py` — the showdown table.

## Steps
1. Generate data: 60 benign runs (Spec 00, cheap since tools are mocked) split
   50 train / 10 validation; plus the 12 injected runs from Spec 05 as the
   anomalous test half (+ 12 held-out benign).
2. Train EPI, semantic, and combined (concatenated features) detectors.
3. Evaluate all three: accuracy, F1, FPR, mean detection latency.
4. Run the LLM-judge baseline (Spec 06 localizer in detect-only mode) on the same
   test set; record latency + token cost per run.
5. Add the classification layer on top of the best detector; measure FPR reduction.
6. Write `telemetry/SHOWDOWN.md`: detector vs judge on F1 / latency / cost, plus
   which injections each detector type caught (expect: loop → EPI wins;
   drop-handoff → semantic wins; matching the paper's EPI-vs-semantic discussion).

## Success criteria
- Combined detector F1 within striking distance of the LLM judge at ≥100x lower
  latency and $0 marginal cost — your own version of the paper's 148x headline.
- The layered pipeline runs end to end: detect → classify → (Spec 06) localize.

## Stretch
- Concept drift experiment: change the Writer prompt meaningfully, watch the FPR
  spike on new benign runs, retrain, and note the operational cost — the paper's
  honest limitation, felt first-hand.
