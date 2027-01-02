from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import types
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_CODEMODE_PATH = _ROOT / "src" / "citadel" / "tools" / "codemode.py"


def _load_codemode() -> types.ModuleType:
    """Load codemode.py directly without triggering unrelated package imports."""
    bounds_path = _ROOT / "src" / "citadel" / "tools" / "bounds.py"
    if "citadel.tools.bounds" not in sys.modules:
        bounds_spec = importlib.util.spec_from_file_location("citadel.tools.bounds", bounds_path)
        assert bounds_spec and bounds_spec.loader
        bounds_mod = importlib.util.module_from_spec(bounds_spec)
        sys.modules["citadel.tools.bounds"] = bounds_mod
        bounds_spec.loader.exec_module(bounds_mod)
    spec = importlib.util.spec_from_file_location("citadel_codemode_under_test", _CODEMODE_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


codemode = _load_codemode()


class CodemodeStdinBoundTests(unittest.TestCase):
    def test_bootstrap_accepts_payload_within_limit(self) -> None:
        raw = json.dumps({"source": "print(6 * 7)", "limit": 1024}, allow_nan=False).encode("utf-8")
        self.assertLessEqual(len(raw), codemode.MAX_STDIN_BYTES)
        result = codemode.run("print(6 * 7)", output_limit=1024)
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(result.stdout, "42\n")
        self.assertEqual(result.stderr, "")
        self.assertFalse(result.timed_out)

    def test_bootstrap_rejects_oversized_stdin_payload(self) -> None:
        oversized = b" " * (codemode.MAX_STDIN_BYTES + 1)
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", codemode._BOOTSTRAP],
            input=oversized,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=5,
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(b"ValueError", proc.stderr)
        self.assertIn(b"stdin payload exceeds", proc.stderr)
        self.assertNotIn(b"\x1eCITADEL-CODE-RESULT ", proc.stdout)

    def test_bootstrap_rejects_exactly_limit_plus_one_utf8_bytes(self) -> None:
        # Multibyte UTF-8 characters exceed MAX_STDIN_BYTES even with fewer chars.
        char = "\u00e9"  # 2 UTF-8 bytes
        count = (codemode.MAX_STDIN_BYTES // 2) + 1
        oversized_utf8 = (char * count).encode("utf-8")
        self.assertGreater(len(oversized_utf8), codemode.MAX_STDIN_BYTES)
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", codemode._BOOTSTRAP],
            input=oversized_utf8,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=5,
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(b"stdin payload exceeds", proc.stderr)


if __name__ == "__main__":
    unittest.main()
