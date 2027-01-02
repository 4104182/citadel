"""Regression tests for output_limit validation in codemode._payload."""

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

    spec = importlib.util.spec_from_file_location("citadel_tools_codemode_limit_test", _MODULE_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


codemode = _load_codemode()


class TestCodemodeOutputLimit(unittest.TestCase):
    def test_rejects_invalid_output_limit(self) -> None:
        for bad in (True, False, 0, -1, -1024, 1.5, "1024", None):
            with self.subTest(output_limit=bad):
                with self.assertRaises(codemode.CodeModeError):
                    codemode._payload("print(1)", bad)

    def test_accepts_positive_int_output_limit(self) -> None:
        raw = codemode._payload("print(1)", 4096)
        data = json.loads(raw.decode("utf-8"))
        self.assertEqual(data, {"source": "print(1)", "limit": 4096})


if __name__ == "__main__":
    unittest.main()
