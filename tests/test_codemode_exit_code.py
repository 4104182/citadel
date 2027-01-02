"""Regression tests for exit_code validation in codemode._parse."""

from __future__ import annotations

import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = _REPO_ROOT / "src" / "citadel" / "tools" / "codemode.py"


def _load_codemode():
    bounds_stub = types.ModuleType("citadel.tools.bounds")
    bounds_stub.DEFAULT_OUTPUT_LIMIT = 65_536
    sys.modules.setdefault("citadel", types.ModuleType("citadel"))
    sys.modules.setdefault("citadel.tools", types.ModuleType("citadel.tools"))
    sys.modules.setdefault("citadel.tools.bounds", bounds_stub)

    spec = importlib.util.spec_from_file_location("citadel_tools_codemode_under_test", _MODULE_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


codemode = _load_codemode()


def _frame(payload: dict) -> bytes:
    return b"\x1eCITADEL-CODE-RESULT " + json.dumps(payload).encode("utf-8") + b"\n"


class TestCodemodeExitCode(unittest.TestCase):
    def test_rejects_bool_float_and_str_exit_code(self) -> None:
        for bad in (False, True, 0.0, 0.9, "0", "1", None, []):
            with self.subTest(exit_code=bad):
                raw = _frame({"stdout": "ok", "stderr": "", "exit_code": bad, "truncated": False})
                self.assertIsNone(codemode._parse(raw))

    def test_accepts_int_and_default_exit_code(self) -> None:
        raw = _frame({"stdout": "hi", "stderr": "", "exit_code": 0, "truncated": False})
        parsed = codemode._parse(raw)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.exit_code, 0)
        self.assertEqual(parsed.stdout, "hi")

        raw_default = _frame({"stdout": "no-code", "stderr": "", "truncated": False})
        parsed_default = codemode._parse(raw_default)
        self.assertIsNotNone(parsed_default)
        assert parsed_default is not None
        self.assertEqual(parsed_default.exit_code, 1)


if __name__ == "__main__":
    unittest.main()
