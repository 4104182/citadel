from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "cohens_kappa.py"


def _load_module() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("cohens_kappa_under_test", _SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


cohens_kappa = _load_module()


class CohensKappaIoTests(unittest.TestCase):
    def test_reads_valid_regular_json_file(self) -> None:
        items = [{"id": f"t-{i}", "human": 2 + (i % 2), "judge": 2 + (i % 2)} for i in range(20)]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "labels.json"
            path.write_text(json.dumps({"items": items}, allow_nan=False), encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cohens_kappa.main([str(path), "--json"])
            self.assertEqual(rc, 0)
            out = json.loads(buf.getvalue())
            self.assertEqual(out["n"], 20)
            self.assertTrue(out["gating_allowed"])

    def test_rejects_symlink_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target.json"
            target.write_text(json.dumps({"items": []}, allow_nan=False), encoding="utf-8")
            link = Path(tmp) / "link.json"
            link.symlink_to(target)
            with self.assertRaises(OSError):
                cohens_kappa.main([str(link), "--json"])

    def test_rejects_fifo_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "labels.fifo"
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                cohens_kappa.main([str(fifo), "--json"])

    def test_rejects_oversized_input_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "big.json"
            path.write_bytes(b" " * (cohens_kappa.MAX_INPUT_BYTES + 1))
            with self.assertRaises(ValueError):
                cohens_kappa.main([str(path), "--json"])


if __name__ == "__main__":
    unittest.main()
