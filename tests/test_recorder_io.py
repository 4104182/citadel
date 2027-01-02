from __future__ import annotations

import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "evals" / "recorder.py"


def _load_module():
    db_stub = types.ModuleType("citadel.db")
    db_stub.tenant_connection = lambda *args, **kwargs: None

    schema_stub = types.ModuleType("citadel.evals.schema")
    schema_stub.EVENT_FIELDS = {"model.call": frozenset({"run_id"})}
    schema_stub.check_events = lambda events, tenant: []

    with mock.patch.dict(
        sys.modules,
        {"citadel.db": db_stub, "citadel.evals.schema": schema_stub},
    ):
        spec = importlib.util.spec_from_file_location("recorder_io_test", MODULE_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


class TestRecorderAtomicWrite(unittest.TestCase):
    def test_refuses_symlink_destination(self) -> None:
        mod = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target = tmp_path / "target.json"
            target.write_text('{"keep": true}\n', encoding="utf-8")
            link = tmp_path / "run.json"
            link.symlink_to(target)

            with mock.patch.object(mod, "export_run", return_value=[{"type": "model.call"}]):
                with self.assertRaises(ValueError):
                    mod.main(["--tenant", "lab-a", "--run", "r1", "--dsn", "postgresql://x", "--out", str(link)])

            self.assertEqual(target.read_text(encoding="utf-8"), '{"keep": true}\n')

    def test_writes_regular_file_atomically_and_leaves_no_temp_file(self) -> None:
        mod = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out = tmp_path / "run.json"

            with mock.patch.object(mod, "export_run", return_value=[{"type": "model.call", "run_id": "r1"}]):
                rc = mod.main(["--tenant", "lab-a", "--run", "r1", "--dsn", "postgresql://x", "--out", str(out)])

            self.assertEqual(rc, 0)
            self.assertTrue(out.is_file())
            self.assertIn('"run_id": "r1"', out.read_text(encoding="utf-8"))
            self.assertEqual(list(tmp_path.iterdir()), [out])


if __name__ == "__main__":
    unittest.main()
