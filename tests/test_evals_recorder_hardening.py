import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "src" / "citadel" / "evals" / "recorder.py"


def _load_recorder():
    db_stub = types.ModuleType("citadel.db")
    db_stub.tenant_connection = lambda *_a, **_kw: None
    schema_stub = types.ModuleType("citadel.evals.schema")
    schema_stub.EVENT_FIELDS = {"model.call": frozenset({"run_id"})}
    schema_stub.check_events = lambda *_a, **_kw: []

    saved = {}
    for name, mod in (
        ("citadel", types.ModuleType("citadel")),
        ("citadel.db", db_stub),
        ("citadel.evals", types.ModuleType("citadel.evals")),
        ("citadel.evals.schema", schema_stub),
    ):
        saved[name] = sys.modules.get(name)
        sys.modules[name] = mod
    try:
        spec = importlib.util.spec_from_file_location("evals_recorder_hardening", SCRIPT)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for name, prev in saved.items():
            if prev is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = prev


recorder = _load_recorder()


class TestEvalsRecorderHardening(unittest.TestCase):
    def test_rows_to_events_rejects_non_dict_payload(self):
        for bad_payload in ("[1, 2]", "null", '"hello"', "42"):
            with self.subTest(payload=bad_payload):
                with self.assertRaises(ValueError) as ctx:
                    recorder.rows_to_events([(1, "model.call", bad_payload)])
                self.assertIn("object", str(ctx.exception).lower())

    def test_main_writes_output_atomically_as_utf8(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run.json"
            events = [{"type": "model.call", "audit_id": "1", "run_id": "r1"}]
            replace_calls = []
            orig_replace = os.replace

            def tracking_replace(src, dst):
                replace_calls.append((src, dst))
                return orig_replace(src, dst)

            with (
                mock.patch.object(recorder, "export_run", return_value=events),
                mock.patch.object(recorder, "check_events", return_value=[]),
                mock.patch("os.replace", side_effect=tracking_replace),
            ):
                rc = recorder.main(
                    ["--tenant", "lab-a", "--run", "r1", "--dsn", "postgresql:///x", "--out", str(out)]
                )
            self.assertEqual(rc, 0)
            self.assertTrue(out.exists())
            self.assertEqual(len(replace_calls), 1)
            self.assertEqual(list(Path(tmp).iterdir()), [out])


if __name__ == "__main__":
    unittest.main()
