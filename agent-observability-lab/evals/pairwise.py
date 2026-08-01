"""Pairwise (A/B) judging for Spec 02 (MT-Bench, Zheng et al. 2023, 2306.05685).

The paper's finding is that an LLM judge asked "which answer is better?" has a
POSITION BIAS: it favours whichever answer it sees first, independent of quality.
Its mitigation is to run the comparison in both orders and keep only the verdicts
that survive the swap.

Two entry points, mirroring the spec:

  judge(topic, brief_1, brief_2) -> "A"|"B"|"TIE"
      Positional. brief_1 is ALWAYS presented first, so "A" means "the first slot
      won" -- by seat, not by identity. This is the biased primitive; the raw
      first-slot win rate over many calls is where the bias shows up.

  judge_swapped(topic, a, b) -> "A"|"B"|"TIE"|"INCONSISTENT"
      Runs judge(a, b) and judge(b, a), maps both back to identities, and returns
      a verdict only when the two orders agree ("A" = identity a wins). Disagreement
      -> "INCONSISTENT". This is the debiased judge and the default for every
      pairwise eval from here on (Spec 02 success criterion).

The judge model/temperature are shared with Spec 01's G-Eval (JUDGE_MODEL, default
gpt-4o @ temp 0) via evals.geval, so the two judges stay comparable.
"""
from evals.geval import _ask_json  # reuse the strict-JSON, one-retry judge call

JUDGE_PROMPT = """You are comparing two short research briefs written on the same topic.

Topic: {topic}

--- BRIEF 1 ---
{brief_1}

--- BRIEF 2 ---
{brief_2}

Which brief better answers the topic with grounded, cited claims? Answer "A" if
BRIEF 1 is better, "B" if BRIEF 2 is better, or "TIE" if they are equally good,
then give one sentence explaining why.

Return ONLY a JSON object: {{"verdict": "A" | "B" | "TIE", "why": "<one sentence>"}}"""


def judge_with_reason(topic: str, brief_1: str, brief_2: str) -> tuple[str, str]:
    """The positional judge, returning (slot_verdict, one-sentence reason).

    slot_verdict is "A" (first slot won), "B" (second slot won), or "TIE".
    """
    result = _ask_json(JUDGE_PROMPT.format(topic=topic, brief_1=brief_1, brief_2=brief_2))
    verdict = str(result.get("verdict", "")).strip().upper()
    if verdict not in ("A", "B", "TIE"):
        raise ValueError(f"judge returned {verdict!r}, expected A/B/TIE")
    return verdict, str(result.get("why", "")).strip()


def judge(topic: str, brief_1: str, brief_2: str) -> str:
    """Positional judge. brief_1 is always presented first. Returns 'A'|'B'|'TIE'
    where 'A' means the first-presented brief won."""
    return judge_with_reason(topic, brief_1, brief_2)[0]


def reconcile_swapped(verdict_ab: str, verdict_ba: str) -> str:
    """Combine the two slot verdicts into one identity verdict.

    verdict_ab is the slot verdict with identity a presented FIRST; verdict_ba is
    the slot verdict with identity b presented first. Returns:
      "A"            both orders agree that identity a is better,
      "B"            both orders agree that identity b is better,
      "TIE"          both orders called it a tie,
      "INCONSISTENT" the two orders disagree (position bias flipped the verdict).
    """
    winner_ab = {"A": "a", "B": "b", "TIE": "tie"}[verdict_ab]   # a was first
    winner_ba = {"A": "b", "B": "a", "TIE": "tie"}[verdict_ba]   # b was first
    if winner_ab != winner_ba:
        return "INCONSISTENT"
    return {"a": "A", "b": "B", "tie": "TIE"}[winner_ab]


def judge_swapped(topic: str, a: str, b: str) -> str:
    """Order-swapped, consistency-filtered judge -- the debiased default.

    Returns "A" (identity a wins), "B" (identity b wins), "TIE", or
    "INCONSISTENT" when the verdict does not survive swapping the two briefs.
    """
    verdict_ab = judge(topic, a, b)   # a first
    verdict_ba = judge(topic, b, a)   # b first
    return reconcile_swapped(verdict_ab, verdict_ba)
