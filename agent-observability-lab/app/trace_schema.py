"""The trace file contract, versioned: validate on write and on read.

    python -m app.trace_schema                 # validate every data/traces/*.json
    python -m app.trace_schema --stamp         # add schema_version to unversioned files

Every data/traces/<run_id>.json carries "schema_version". Each supported version
has a JSON Schema at schema/trace-v<N>.json and a fixture at
tests/fixtures/trace-v<N>.json. Readers reject files with a missing or unknown
version instead of guessing; the exporter validates before it writes, so an
exporter change that alters the shape fails loudly until the version is bumped.

To bump: add schema/trace-v<N+1>.json, set CURRENT_VERSION, add the fixture,
and decide whether readers still accept v<N> (keep it in SUPPORTED_VERSIONS).
"""
import argparse
import json
import sys
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

LAB_DIR = Path(__file__).resolve().parent.parent
SCHEMA_DIR = LAB_DIR / "schema"
TRACES_DIR = LAB_DIR / "data" / "traces"

CURRENT_VERSION = 1
SUPPORTED_VERSIONS = (1,)


class TraceSchemaError(ValueError):
    """A trace file that does not match a supported schema version."""


@lru_cache(maxsize=None)
def _validator(version: int) -> Draft202012Validator:
    return Draft202012Validator(json.loads((SCHEMA_DIR / f"trace-v{version}.json").read_text()))


def validate(trace: dict, source: str = "trace") -> dict:
    """Return trace unchanged if it matches its declared version; raise otherwise."""
    if not isinstance(trace, dict):
        raise TraceSchemaError(f"{source}: expected a JSON object, got {type(trace).__name__}")
    version = trace.get("schema_version")
    if version is None:
        raise TraceSchemaError(
            f"{source}: no schema_version. Trace files predating the versioned "
            f"contract can be stamped with: python -m app.trace_schema --stamp")
    if version not in SUPPORTED_VERSIONS:
        raise TraceSchemaError(
            f"{source}: schema_version {version!r} is not supported "
            f"(supported: {list(SUPPORTED_VERSIONS)}). Add schema/trace-v{version}.json "
            f"and teach the readers about it, or re-export with the current exporter.")
    errors = sorted(_validator(version).iter_errors(trace), key=lambda e: list(e.path))
    if errors:
        e = errors[0]
        where = "/".join(str(p) for p in e.path) or "(root)"
        raise TraceSchemaError(
            f"{source}: does not match trace-v{version} at {where}: {e.message}"
            + (f" (+{len(errors) - 1} more)" if len(errors) > 1 else ""))
    return trace


def load_trace(path) -> dict:
    path = Path(path)
    return validate(json.loads(path.read_text()), source=str(path))


def load_run(run_id: str) -> dict:
    return load_trace(TRACES_DIR / f"{run_id}.json")


def dump_trace(trace: dict, path) -> str:
    """Validate, then write. Nothing invalid reaches data/traces/."""
    path = Path(path)
    validate(trace, source=f"export of {trace.get('run_id', '?')}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(trace, indent=2, default=str))
    return str(path)


def main():
    p = argparse.ArgumentParser(description="Validate trace files against the schema.")
    p.add_argument("--stamp", action="store_true",
                   help=f"add schema_version={CURRENT_VERSION} to files that lack it, "
                        "only if they then validate")
    args = p.parse_args()

    bad = 0
    paths = sorted(TRACES_DIR.glob("*.json"))
    for path in paths:
        trace = json.loads(path.read_text())
        if args.stamp and "schema_version" not in trace:
            trace = {"schema_version": CURRENT_VERSION, **trace}
            try:
                dump_trace(trace, path)
                print(f"[{path.stem}] stamped v{CURRENT_VERSION}")
            except TraceSchemaError as e:
                bad += 1
                print(f"[{path.stem}] NOT stamped: {e}", file=sys.stderr)
            continue
        try:
            validate(trace, source=path.name)
        except TraceSchemaError as e:
            bad += 1
            print(e, file=sys.stderr)
    print(f"{len(paths) - bad}/{len(paths)} trace files valid")
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
