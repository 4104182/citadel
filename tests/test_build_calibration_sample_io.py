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
_SCRIPT = _ROOT / "scripts" / "build-calibration-sample.py"


def _load_module() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("build_calibration_sample_under_test", _SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


bcs = _load_module()


class BuildCalibrationSampleIoTests(unittest.TestCase):
    def test_check_rejects_fifo_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "sample.fifo"
            os.mkfifo(fifo)
            with mock.patch.object(bcs, "SAMPLE", fifo):
                with self.assertRaises(ValueError):
                    bcs.main(["--check"])

    def test_check_rejects_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "real.json"
            target.write_text(json.dumps({"cases": []}, allow_nan=False), encoding="utf-8")
            link = Path(tmp) / "sample.json"
            link.symlink_to(target)
            with mock.patch.object(bcs, "SAMPLE", link):
                with self.assertRaises(OSError):
                    bcs.main(["--check"])

    def test_check_rejects_oversized_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "big.json"
            path.write_bytes(b" " * (bcs.MAX_ARTIFACT_BYTES + 1))
            with mock.patch.object(bcs, "SAMPLE", path):
                with self.assertRaises(ValueError):
                    bcs.main(["--check"])

    def test_build_rejects_fifo_golden_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "golden.fifo"
            os.mkfifo(fifo)
            with mock.patch.object(bcs, "GOLDEN", fifo):
                with self.assertRaises(ValueError):
                    bcs.build()

    def test_write_atomic_writes_regular_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sample.json"
            payload = json.dumps({"ok": True}, allow_nan=False) + "\n"
            bcs._write_atomic(out, payload)
            self.assertEqual(out.read_text(encoding="utf-8"), payload)


if __name__ == "__main__":
    unittest.main()
