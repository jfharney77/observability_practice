# Spec 00 setup (Langfuse variant)

This implementation uses **self-hosted Langfuse** as the trace backend instead
of the spec's Phoenix/OpenInference suggestion. The `data/` outputs (briefs,
runs.jsonl, traces/<run_id>.json) keep the exact contract specs 01–07 expect.

## One-time setup

1. **Container engine: podman** (Docker Desktop WSL integration is off). Note
   that `podman compose` delegates to Docker Desktop's Windows docker-compose
   binary and will not work — use `podman-compose`, installed in `.venv`:

   ```bash
   .venv/bin/pip install podman-compose
   ```

2. **Start Langfuse** (first boot pulls images and takes a few minutes):

   ```bash
   cd langfuse && ../.venv/bin/podman-compose up -d   # ...down to stop
   ```

   Postgres is published on host port **5433**, not the upstream default 5432,
   because a native WSL PostgreSQL 16 service already binds 5432. Langfuse's
   own services reach postgres over the container network, so only host-side
   access is affected.

   The override file auto-provisions the org, project, and API keys — no UI
   setup needed. UI: http://localhost:3000, login `jfharney@gmail.com` /
   `spec00-local-password` (local-only credentials).

3. **Environment:**

   ```bash
   cp .env.example .env   # then put your real OPENAI_API_KEY in .env
   ```

4. **Python env** (already created):

   ```bash
   python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
   ```

## Running

```bash
source .venv/bin/activate

# single run
python -m app.run --topic "multi-agent observability" --run-id demo-1

# batch of 20 (starter corpus of benign runs)
python -m app.run --topic "multi-agent observability" --run-id corpus --n 20

# export traces from Langfuse to data/traces/<run_id>.json (the spec 05–07 contract)
python -m app.export_traces --run-id demo-1
python -m app.export_traces --all
```

Each run leaves behind: `data/briefs/<run_id>.md`, a row in `data/runs.jsonl`,
and (after export) `data/traces/<run_id>.json`. In the Langfuse UI, each run is
a session named by its run_id: one trace, with child spans per agent node, LLM
generations with token counts, and tool spans with input/output.
