"""The two tools of the base app: a canned web_search and save_brief.

web_search is deterministic and offline: it matches query words against
keyword-tagged snippets in data/fixtures/search_snippets.json.
"""
import json
from pathlib import Path

from langchain_core.tools import tool

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
FIXTURE_PATH = DATA_DIR / "fixtures" / "search_snippets.json"

# save_brief's spec-mandated signature is save_brief(text), so the current
# run_id is provided out-of-band by app.run before each graph invocation.
_current_run_id: dict = {"value": None}


def set_run_id(run_id: str) -> None:
    _current_run_id["value"] = run_id


def get_run_id() -> str:
    if not _current_run_id["value"]:
        raise RuntimeError("run_id not set — call tools.set_run_id() first")
    return _current_run_id["value"]


@tool
def web_search(query: str) -> str:
    """Search the web for a query. Returns up to 3 results as JSON with
    title, url, and snippet fields."""
    fixture = json.loads(FIXTURE_PATH.read_text())
    words = {w.strip(".,?!\"'()").lower() for w in query.split()}
    hits = [
        s for s in fixture["snippets"]
        if words & {k.lower() for k in s["keywords"]}
    ]
    results = (hits or fixture["default"])[:3]
    return json.dumps(
        [{"title": s["title"], "url": s["url"], "snippet": s["snippet"]} for s in results],
        indent=2,
    )


@tool
def save_brief(text: str) -> str:
    """Save the final brief. Returns the path it was written to."""
    path = DATA_DIR / "briefs" / f"{get_run_id()}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return str(path)
