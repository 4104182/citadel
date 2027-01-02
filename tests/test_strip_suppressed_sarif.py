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
_SCRIPT = _ROOT / "scripts" / "strip-suppressed-sarif.py"


def _load_module() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("strip_suppressed_sarif", _SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


sarif = _load_module()


class StripSuppressedSarifTests(unittest.TestCase):
    def test_strips_suppressed_results_from_regular_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "semgrep.sarif"
            doc = {
                "runs": [
                    {
                        "results": [
                            {"ruleId": "r1", "suppressions": [{"kind": "inSource"}]},
                            {"ruleId": "r2"},
                        ]
                    }
                ]
            }
            path.write_text(json.dumps(doc, allow_nan=False), encoding="utf-8")
            rc = sarif.main(["strip-suppressed-sarif.py", str(path)])
            self.assertEqual(rc, 0)
            updated = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual([r["ruleId"] for r in updated["runs"][0]["results"]], ["r2"])

    def test_missing_file_returns_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing.sarif"
            self.assertEqual(sarif.main(["strip-suppressed-sarif.py", str(path)]), 0)

    def test_rejects_symlink_without_modifying_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target.sarif"
            original = json.dumps(
                {"runs": [{"results": [{"ruleId": "r1", "suppressions": [{"kind": "inSource"}]}]}]},
                allow_nan=False,
            )
            target.write_text(original, encoding="utf-8")
            link = Path(tmp) / "link.sarif"
            link.symlink_to(target)
            with self.assertRaises(OSError):
                sarif.main(["strip-suppressed-sarif.py", str(link)])
            self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_rejects_fifo_without_blocking(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "semgrep.fifo"
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                sarif.main(["strip-suppressed-sarif.py", str(fifo)])

    def test_rejects_oversized_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "big.sarif"
            path.write_bytes(b" " * (sarif.MAX_SARIF_BYTES + 1))
            with self.assertRaises(ValueError):
                sarif.main(["strip-suppressed-sarif.py", str(path)])


if __name__ == "__main__":
    unittest.main()
