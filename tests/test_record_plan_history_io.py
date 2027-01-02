from __future__ import annotations

import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "record-plan-history.py"


class _FakeHistory:
    def to_json(self) -> str:
        return '{"events": [{"id": 1, "identity": "host-a"}]}'


class _FakeScript:
    history = _FakeHistory()


def _load_module():
    fake_mod = types.ModuleType("tests.test_planned_run")
    fake_mod.INDEPENDENT = ()

    async def _fake_run(nodes=()):
        return None, _FakeScript()

    fake_mod.run = _fake_run

    with mock.patch.dict(sys.modules, {"tests.test_planned_run": fake_mod}):
        spec = importlib.util.spec_from_file_location("record_plan_history_io_test", SCRIPT)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


class TestRecordPlanHistoryAtomicWrite(unittest.TestCase):
    def test_refuses_symlink_destination(self) -> None:
        mod = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target = tmp_path / "target.json"
            target.write_text('{"keep": true}\n', encoding="utf-8")
            link = tmp_path / "planned_run_history.json"
            link.symlink_to(target)

            with mock.patch.object(mod, "FIXTURE", link):
                with self.assertRaises(ValueError):
                    mod.main()

            self.assertEqual(target.read_text(encoding="utf-8"), '{"keep": true}\n')

    def test_writes_regular_file_atomically_and_leaves_no_temp_file(self) -> None:
        mod = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fixture = tmp_path / "fixtures" / "planned_run_history.json"

            with mock.patch.object(mod, "FIXTURE", fixture):
                mod.main()

            self.assertTrue(fixture.is_file())
            self.assertIn('"identity": "replay"', fixture.read_text(encoding="utf-8"))
            self.assertEqual(list(fixture.parent.iterdir()), [fixture])


if __name__ == "__main__":
    unittest.main()
