from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "label-sheet.py"


def _load_module() -> types.ModuleType:
    rubric_stub = types.ModuleType("citadel.evals.rubric")
    rubric_stub.render_evidence = lambda _case: "evidence"
    schema_stub = types.ModuleType("citadel.evals.schema")
    schema_stub.load_cases = lambda _path: []
    sys.modules.setdefault("citadel.evals.rubric", rubric_stub)
    sys.modules.setdefault("citadel.evals.schema", schema_stub)
    spec = importlib.util.spec_from_file_location("label_sheet_under_test", _SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


label_sheet = _load_module()


class LabelSheetIoTests(unittest.TestCase):
    def test_carried_scores_reads_valid_sheet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sheet.md"
            path.write_text("## item-01\nscore: plan=3 grounding=4 recovery=2 escalation=1\n", encoding="utf-8")
            self.assertEqual(
                label_sheet._carried_scores(path),
                {"item-01": "plan=3 grounding=4 recovery=2 escalation=1"},
            )

    def test_carried_scores_returns_empty_for_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.md"
            self.assertEqual(label_sheet._carried_scores(missing), {})

    def test_carried_scores_rejects_fifo_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "sheet.fifo"
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                label_sheet._carried_scores(fifo)

    def test_carried_scores_rejects_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "real.md"
            target.write_text("## item-01\nscore: plan=2\n", encoding="utf-8")
            link = Path(tmp) / "sheet.md"
            link.symlink_to(target)
            with self.assertRaises(OSError):
                label_sheet._carried_scores(link)

    def test_carried_scores_rejects_oversized_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "big.md"
            path.write_bytes(b" " * (label_sheet.MAX_ARTIFACT_BYTES + 1))
            with self.assertRaises(ValueError):
                label_sheet._carried_scores(path)

    def test_write_atomic_writes_regular_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "key.json"
            payload = json.dumps({"ok": True}, allow_nan=False) + "\n"
            label_sheet._write_atomic(out, payload)
            self.assertEqual(out.read_text(encoding="utf-8"), payload)


if __name__ == "__main__":
    unittest.main()
