from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "label-merge.py"


def _load_module() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("label_merge_under_test", _SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


label_merge = _load_module()


class LabelMergeIoTests(unittest.TestCase):
    def _paths(self, tmp: str) -> tuple[Path, Path, Path, Path, Path]:
        base = Path(tmp)
        return (
            base / "sheet.md",
            base / "key.json",
            base / "judge.json",
            base / "human.json",
            base / "labels",
        )

    def _sheet_text(self) -> str:
        return (
            "## item-01\n"
            "score: plan=2 grounding=2 recovery=2 escalation=2\n"
        )

    def test_check_reads_valid_regular_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = self._paths(tmp)
            sheet, key, _judge, human, _labels = paths
            sheet.write_text(self._sheet_text(), encoding="utf-8")
            key.write_text(json.dumps({"items": {"item-01": "id-1"}}, allow_nan=False), encoding="utf-8")
            with mock.patch.object(label_merge, "artifact_paths", return_value=paths):
                rc = label_merge.main(["--check", "--version", "1"])
            self.assertEqual(rc, 0)
            written = json.loads(human.read_text(encoding="utf-8"))
            self.assertEqual(len(written["items"]), 1)

    def test_rejects_symlink_key_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = self._paths(tmp)
            sheet, key, _judge, _human, _labels = paths
            sheet.write_text(self._sheet_text(), encoding="utf-8")
            target = Path(tmp) / "real-key.json"
            target.write_text(json.dumps({"items": {"item-01": "id-1"}}, allow_nan=False), encoding="utf-8")
            key.symlink_to(target)
            with mock.patch.object(label_merge, "artifact_paths", return_value=paths):
                with self.assertRaises(OSError):
                    label_merge.main(["--check", "--version", "1"])

    def test_rejects_fifo_sheet_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            paths = self._paths(tmp)
            sheet, key, _judge, _human, _labels = paths
            os.mkfifo(sheet)
            key.write_text(json.dumps({"items": {}}, allow_nan=False), encoding="utf-8")
            with mock.patch.object(label_merge, "artifact_paths", return_value=paths):
                with self.assertRaises(ValueError):
                    label_merge.main(["--check", "--version", "1"])

    def test_rejects_oversized_judge_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = self._paths(tmp)
            sheet, key, judge, _human, _labels = paths
            sheet.write_text(self._sheet_text(), encoding="utf-8")
            key.write_text(json.dumps({"items": {"item-01": "id-1"}}, allow_nan=False), encoding="utf-8")
            judge.write_bytes(b" " * (label_merge.MAX_ARTIFACT_BYTES + 1))
            with mock.patch.object(label_merge, "artifact_paths", return_value=paths):
                with self.assertRaises(ValueError):
                    label_merge.main(["--version", "1"])


if __name__ == "__main__":
    unittest.main()
