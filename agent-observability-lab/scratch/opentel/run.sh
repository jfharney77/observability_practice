#!/usr/bin/env bash
# Run the OpenTelemetry test script, installing dependencies on first use.
# Uses uv if available (fast), otherwise falls back to python3 -m venv + pip.
set -euo pipefail

cd "$(dirname "$0")"

DEPS=(opentelemetry-sdk)

if command -v uv >/dev/null 2>&1; then
    # uv run creates/updates .venv automatically from --with deps
    exec uv run --with "${DEPS[*]}" python main.py
fi

if [ ! -d .venv ]; then
    python3 -m venv .venv
    .venv/bin/pip install --quiet "${DEPS[@]}"
fi
exec .venv/bin/python main.py
