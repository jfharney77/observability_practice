"""Per-run defect labels, so no spec trains on runs that break its premise.

    python -m app.corpus_labels            # rewrite data/run_labels.jsonl
    python -m app.corpus_labels --check    # exit 1 if the file is stale

Deterministic, no LLM. One line per trace in data/traces/:
    {"run_id", "family", "web_search_calls", "search_limit_violated",
     "brief_urls", "no_citation"}

- search_limit_violated: more web_search TOOL spans than RESEARCHER_SYSTEM
  allows (SEARCH_LIMIT = 4). The app never enforced it; CORPUS.md defect 1.
- no_citation: the brief contains no URL at all (placeholder "N/A" sources or
  unsubstituted "<url>" template text). CORPUS.md defect 2.
- family: corpus | demo | inject | other, from the run_id prefix.

The corpus was kept, not regenerated (see data/traces/CORPUS.md, "Decision"),
so every consumer must pick a subset explicitly via select_runs(). There is no
default subset on purpose.
"""
import argparse
import json
import re
import sys

from app.tools import DATA_DIR

TRACES_DIR = DATA_DIR / "traces"
BRIEFS_DIR = DATA_DIR / "briefs"
LABELS_PATH = DATA_DIR / "run_labels.jsonl"

SEARCH_LIMIT = 4  # "at most 4 searches total" in app/graph.py RESEARCHER_SYSTEM
URL_RE = re.compile(r"https?://[^\s)\]>]+")

# subset name -> predicate over a label row. Every consumer names one.
SUBSETS = {
    "all": lambda r: True,
    "search_limit_ok": lambda r: not r["search_limit_violated"],
    "cited": lambda r: not r["no_citation"],
    "clean": lambda r: not r["search_limit_violated"] and not r["no_citation"],
    "search_limit_violated": lambda r: r["search_limit_violated"],
    "no_citation": lambda r: r["no_citation"],
}


def family_of(run_id: str) -> str:
    for prefix in ("corpus", "demo", "inject"):
        if run_id.startswith(prefix + "-"):
            return prefix
    return "other"


def label_run(run_id: str) -> dict:
    trace = json.loads((TRACES_DIR / f"{run_id}.json").read_text())
    searches = sum(1 for s in trace["spans"]
                   if s["kind"] == "TOOL" and s["name"] == "web_search")
    brief_path = BRIEFS_DIR / f"{run_id}.md"
    urls = len(set(URL_RE.findall(brief_path.read_text()))) if brief_path.exists() else 0
    return {
        "run_id": run_id,
        "family": family_of(run_id),
        "web_search_calls": searches,
        "search_limit_violated": searches > SEARCH_LIMIT,
        "brief_urls": urls,
        "no_citation": urls == 0,
    }


def build_labels() -> list[dict]:
    return [label_run(p.stem) for p in sorted(TRACES_DIR.glob("*.json"))]


def load_labels() -> dict[str, dict]:
    if not LABELS_PATH.exists():
        raise FileNotFoundError(f"no {LABELS_PATH} — run python -m app.corpus_labels")
    with LABELS_PATH.open() as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return {r["run_id"]: r for r in rows}


def select_runs(run_ids, subset: str) -> list[str]:
    """Filter run_ids to a named subset. Unlabeled runs are an error, not a pass."""
    if subset not in SUBSETS:
        raise ValueError(f"unknown corpus subset {subset!r}; choose from {sorted(SUBSETS)}")
    labels = load_labels()
    missing = [r for r in run_ids if r not in labels]
    if missing:
        raise LookupError(f"runs without labels (re-run app.corpus_labels): {missing}")
    keep = SUBSETS[subset]
    return [r for r in run_ids if keep(labels[r])]


def main():
    p = argparse.ArgumentParser(description="Label runs with known corpus defects.")
    p.add_argument("--check", action="store_true",
                   help="verify data/run_labels.jsonl matches the traces; write nothing")
    args = p.parse_args()

    rows = build_labels()
    text = "".join(json.dumps(r) + "\n" for r in rows)
    if args.check:
        if not LABELS_PATH.exists() or LABELS_PATH.read_text() != text:
            sys.exit(f"{LABELS_PATH} is stale — run python -m app.corpus_labels")
        print(f"{LABELS_PATH} up to date ({len(rows)} runs)")
        return

    LABELS_PATH.write_text(text)
    corpus = [r for r in rows if r["family"] == "corpus"]
    print(f"{len(rows)} runs labeled -> {LABELS_PATH}")
    print(f"corpus: {len(corpus)} runs, "
          f"search_limit_violated={sum(r['search_limit_violated'] for r in corpus)}, "
          f"no_citation={sum(r['no_citation'] for r in corpus)}, "
          f"clean={sum(SUBSETS['clean'](r) for r in corpus)}")


if __name__ == "__main__":
    main()
