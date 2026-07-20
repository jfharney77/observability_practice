"""G-Eval (Liu et al. 2023, arXiv 2303.16634) for one custom criterion.

Two steps, exactly as the paper describes them:

  1. auto-CoT   -- generate_rubric() asks the LLM to turn a plain-language
                   criterion into its own numbered evaluation steps. Cached to
                   evals/rubrics/<metric>.json so every run is judged against
                   identical steps.
  2. form-fill  -- score() hands the LLM the rubric + evidence + the artifact
                   and takes back strict JSON.

v1 LIMITATION: the paper's final trick is probability-weighted scoring --
sum(p(s) * s) over the token logprobs of the score digit, which de-clumps the
output from integers and correlates better with human judgment. The Chat
Completions logprobs field does not expose alternatives for a constrained JSON
field reliably enough to reproduce that here, so this is plain 1-5 integer
scoring. Expect heavy clumping at 3 and 4; that clumping is the limitation, not
a bug.
"""
import hashlib
import json
import os
from pathlib import Path

from openai import OpenAI

RUBRICS_DIR = Path(__file__).parent / "rubrics"

# The whole point of the recipe: a new metric is a new sentence, not new code.
#
# groundedness is scoped to ATTRIBUTION, not to "no prior knowledge". The Writer
# prompt (app/graph.py WRITER_SYSTEM) only ever constrained sources -- "using
# only sources that appear in the findings" -- and never forbade drawing on
# training knowledge. v1 of this criterion demanded that every claim appear in a
# snippet, which judged the app against a rule it was never given.
#
# v3 is deliberately one plain sentence, as spec 01 step 1 asks. v2 said the same
# thing in ~90 words, but spelled out which placeholder strings to penalise and
# carved out prior knowledge explicitly -- that is rubric logic smuggled into the
# input that is supposed to GENERATE rubric logic. If the auto-CoT step is worth
# anything it should derive those consequences itself. Compare the two by
# criterion_sha in data/scores.jsonl; see evals/CALIBRATION.md.
CRITERIA = {
    "groundedness": (
        "Each bullet's citation supports the sentence it is attached to."
    ),
    "instruction_adherence": (
        "The brief follows the Writer agent's instructions: exactly three markdown "
        "bullet points, each ending with a citation in the form "
        "(Source: <title>, <url>) with a real title and a real URL filled in."
    ),
}

RUBRIC_PROMPT = """You are designing an evaluation rubric.

Criterion to evaluate: {criterion}

Write 3-5 numbered evaluation steps that a careful human evaluator would follow
to assess this criterion in a short research brief, given the evidence the brief
was written from. Steps must be concrete and checkable, and must end with the
evaluator assigning an integer score from 1 to 5.

Return ONLY a JSON object: {{"steps": ["step 1 ...", "step 2 ...", ...]}}"""

SCORE_PROMPT = """You are evaluating a short research brief against one criterion.

Criterion: {criterion}

Evaluation steps:
{steps}

--- EVIDENCE (the researcher's tool outputs, the only material the writer had) ---
{tool_outputs}

--- BRIEF UNDER EVALUATION ---
{brief}

Follow the evaluation steps and assign an integer score from 1 (worst) to 5 (best).

Return ONLY a JSON object: {{"score": <int 1-5>, "reasoning": "<2-3 sentences citing specifics from the brief>"}}"""


def criterion_sha(criterion_text: str) -> str:
    """Short fingerprint of a criterion, stamped on rubrics and score records.

    data/scores.jsonl is append-only, so rewording a criterion silently mixes
    generations of scores under the same metric name. The sha tells them apart.
    Lines with no criterion_sha predate this and used the v1 wording.
    """
    return hashlib.sha1(criterion_text.encode()).hexdigest()[:8]


def _client() -> OpenAI:
    return OpenAI()


def _judge_model() -> str:
    # Deliberately stronger than the app's gpt-4o-mini: a judge no better than
    # the generator can't see the generator's mistakes.
    return os.getenv("JUDGE_MODEL", "gpt-4o")


def judge_temperature() -> float:
    """0 keeps scores reproducible so a change in the numbers means a change in
    the briefs. Raise it (JUDGE_TEMPERATURE=1) to measure the judge's own
    self-consistency -- see run_geval.py --self-consistency."""
    return float(os.getenv("JUDGE_TEMPERATURE", "0"))


def _ask_json(prompt: str, retries: int = 1) -> dict:
    """Strict-JSON call; retry once on parse failure (spec 01 step 2)."""
    last = None
    for _ in range(retries + 1):
        response = _client().chat.completions.create(
            model=_judge_model(),
            temperature=judge_temperature(),
            response_format={"type": "json_object"},
            messages=[{"role": "user", "content": prompt}],
        )
        raw = response.choices[0].message.content
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            last = e
    raise ValueError(f"judge did not return parseable JSON after retry: {last}")


def rubric_path(criterion_text: str, metric: str) -> Path:
    """One file per (metric, criterion wording).

    Filenames carry the sha so rewording a criterion writes a NEW rubric instead
    of overwriting its predecessor -- data/scores.jsonl keeps scores from every
    generation, so the rubrics that produced them have to survive too. (The v1
    and v2 groundedness rubrics were lost this way before the sha was added.)
    """
    return RUBRICS_DIR / f"{metric}.{criterion_sha(criterion_text)}.json"


def generate_rubric(criterion_text: str, metric: str, force: bool = False) -> list[str]:
    """Auto-CoT step. Generated once per metric+wording, then cached and reused."""
    path = rubric_path(criterion_text, metric)
    if path.exists() and not force:
        return json.loads(path.read_text())["steps"]

    result = _ask_json(RUBRIC_PROMPT.format(criterion=criterion_text))
    steps = result["steps"]
    RUBRICS_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {"metric": metric, "criterion": criterion_text,
             "criterion_sha": criterion_sha(criterion_text),
             "judge_model": _judge_model(), "steps": steps},
            indent=2,
        )
    )
    return steps


def score(brief: str, tool_outputs: str, rubric: list[str], criterion: str) -> dict:
    """Form-filling step. Returns {"score": int, "reasoning": str}."""
    steps = "\n".join(f"{i}. {s}" for i, s in enumerate(rubric, 1))
    result = _ask_json(
        SCORE_PROMPT.format(
            criterion=criterion, steps=steps,
            tool_outputs=tool_outputs, brief=brief,
        )
    )
    return {"score": int(result["score"]), "reasoning": result["reasoning"]}
