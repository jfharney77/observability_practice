"""The trace contract: schema, fixtures, exporter, and every consumer (no API, no LLM).

    python -m unittest tests.test_trace_schema        # from agent-observability-lab/

Each supported schema version needs schema/trace-v<N>.json and
tests/fixtures/trace-v<N>.json; every consumer must load every supported
version's fixture. Changing the exporter's output shape fails
test_exporter_output_validates until the schema version is bumped.
"""
import copy
import json
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from app import trace_schema
from app.trace_schema import SUPPORTED_VERSIONS, TraceSchemaError, validate

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def fixture(version: int) -> dict:
    return json.loads((FIXTURES_DIR / f"trace-v{version}.json").read_text())


def fake_observation(i: int, kind: str, parent=None, **extra):
    start = datetime(2026, 7, 20, 12, 0, i, tzinfo=timezone.utc)
    base = dict(
        id=f"obs{i}", parent_observation_id=parent, name=f"span{i}", type=kind,
        start_time=start, end_time=start + timedelta(milliseconds=250),
        model=None, usage=None, input={"q": i}, output={"a": i},
        level="DEFAULT", status_message=None,
    )
    base.update(extra)
    return SimpleNamespace(**base)


class SchemaFiles(unittest.TestCase):
    def test_every_supported_version_has_schema_and_fixture(self):
        for v in SUPPORTED_VERSIONS:
            self.assertTrue((trace_schema.SCHEMA_DIR / f"trace-v{v}.json").exists(), v)
            self.assertTrue((FIXTURES_DIR / f"trace-v{v}.json").exists(), v)

    def test_current_version_is_supported(self):
        self.assertIn(trace_schema.CURRENT_VERSION, SUPPORTED_VERSIONS)

    def test_fixtures_validate(self):
        for v in SUPPORTED_VERSIONS:
            validate(fixture(v), source=f"fixture v{v}")

    def test_every_trace_in_data_validates(self):
        paths = sorted(trace_schema.TRACES_DIR.glob("*.json"))
        self.assertTrue(paths)
        for path in paths:
            trace_schema.load_trace(path)


class Rejection(unittest.TestCase):
    def test_unknown_version_rejected(self):
        trace = fixture(trace_schema.CURRENT_VERSION)
        trace["schema_version"] = 999
        with self.assertRaisesRegex(TraceSchemaError, "999 is not supported"):
            validate(trace)

    def test_missing_version_rejected(self):
        trace = fixture(trace_schema.CURRENT_VERSION)
        del trace["schema_version"]
        with self.assertRaisesRegex(TraceSchemaError, "no schema_version"):
            validate(trace)

    def test_wrong_shape_rejected(self):
        trace = fixture(trace_schema.CURRENT_VERSION)
        trace["spans"][0]["tokens"] = {"input": 1, "output": 2}
        with self.assertRaisesRegex(TraceSchemaError, "spans/0/tokens"):
            validate(trace)

    def test_dump_refuses_invalid_trace(self):
        trace = fixture(trace_schema.CURRENT_VERSION)
        trace["spans"][0]["kind"] = "NOT_A_KIND"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bad.json"
            with self.assertRaises(TraceSchemaError):
                trace_schema.dump_trace(trace, out)
            self.assertFalse(out.exists())


class Exporter(unittest.TestCase):
    def observations(self):
        usage = SimpleNamespace(input=10, output=5, total=15)
        return [
            fake_observation(2, "GENERATION", parent="obs0", model="gpt-4o-mini",
                             usage=usage, input=[{"role": "user", "content": "hi"}]),
            fake_observation(0, "CHAIN"),
            fake_observation(1, "TOOL", parent="obs0", output=[{"title": "t", "url": "u"}]),
        ]

    def test_exporter_output_validates(self):
        from app.export_traces import build_trace

        trace = build_trace("run-x", "trace-x", self.observations())
        validate(trace, source="build_trace")
        self.assertEqual(trace["schema_version"], trace_schema.CURRENT_VERSION)
        self.assertEqual([s["span_id"] for s in trace["spans"]], ["obs0", "obs1", "obs2"])

    def test_exporter_shape_change_fails_validation(self):
        from app import export_traces

        original = export_traces._normalize

        def with_extra_field(obs):
            return {**original(obs), "cost_usd": 0.0}

        with mock.patch.object(export_traces, "_normalize", with_extra_field):
            trace = export_traces.build_trace("run-x", "trace-x", self.observations())
        with self.assertRaisesRegex(TraceSchemaError, "cost_usd"):
            validate(trace)


class Consumers(unittest.TestCase):
    """Every reader of data/traces/ loads each supported version."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        patcher = mock.patch.object(trace_schema, "TRACES_DIR", self.tmp)
        patcher.start()
        self.addCleanup(patcher.stop)

    def install(self, version: int) -> tuple[str, Path]:
        trace = fixture(version)
        run_id = f"fixture-v{version}"
        trace["run_id"] = run_id
        path = self.tmp / f"{run_id}.json"
        path.write_text(json.dumps(trace))
        return run_id, path

    def test_consumers_load_each_version(self):
        from app import corpus_labels
        from evals import judge_tools, run_geval
        from telemetry import classify, features
        from tracedbg import serialize

        for v in SUPPORTED_VERSIONS:
            with self.subTest(version=v):
                run_id, path = self.install(v)
                trace = serialize.load_trace(run_id)
                for strategy in serialize.STRATEGIES:
                    self.assertTrue(serialize.serialize(trace, strategy))

                t = features.load_trace(path)
                self.assertEqual(len(features.epi_vector(t)), len(features.EPI_NAMES))
                self.assertIsInstance(features.semantic_text(t), str)
                self.assertTrue(classify.compact(t))

                self.assertTrue(judge_tools.read_trace(run_id, name="web_search", kind="TOOL"))
                self.assertIn("QUERY:", run_geval.tool_outputs_for(run_id))

                label = corpus_labels.label_run(run_id, {})
                self.assertEqual(label["web_search_calls"], 3)

    def test_consumers_reject_unknown_version(self):
        from evals import judge_tools
        from tracedbg import serialize

        run_id, path = self.install(trace_schema.CURRENT_VERSION)
        trace = json.loads(path.read_text())
        trace["schema_version"] = 999
        path.write_text(json.dumps(trace))
        for load in (serialize.load_trace, judge_tools.read_trace):
            with self.assertRaises(TraceSchemaError):
                load(run_id)


if __name__ == "__main__":
    unittest.main()
