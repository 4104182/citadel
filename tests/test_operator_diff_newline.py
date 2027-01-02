"""Regression tests rejecting trailing newlines in operator.diff repo/ref validation."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = _REPO_ROOT / "src" / "citadel" / "operator" / "diff.py"


def _load_diff():
    tools_stub = types.ModuleType("citadel.tools")
    tools_stub.CommandDenied = type("CommandDenied", (Exception,), {})
    tools_stub.match = lambda argv, agent: None

    bounds_stub = types.ModuleType("citadel.tools.bounds")
    bounds_stub.DEFAULT_OUTPUT_LIMIT = 65_536
    bounds_stub.bound = lambda text, limit=65_536: types.SimpleNamespace(text=text)

    sys.modules.setdefault("citadel", types.ModuleType("citadel"))
    sys.modules.setdefault("citadel.tools", tools_stub)
    sys.modules.setdefault("citadel.tools.bounds", bounds_stub)

    spec = importlib.util.spec_from_file_location("citadel_operator_diff_under_test", _MODULE_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


diff = _load_diff()


class TestOperatorDiffTrailingNewline(unittest.TestCase):
    def test_rejects_trailing_newline_in_repo(self) -> None:
        with self.assertRaises(diff.DiffUnavailable):
            diff.compare_argv({"repo": "owner/repo\n", "base": "main", "head": "fix/1"})

    def test_rejects_trailing_newline_in_base(self) -> None:
        with self.assertRaises(diff.DiffUnavailable):
            diff.compare_argv({"repo": "owner/repo", "base": "main\n", "head": "fix/1"})

    def test_rejects_trailing_newline_in_head(self) -> None:
        with self.assertRaises(diff.DiffUnavailable):
            diff.compare_argv({"repo": "owner/repo", "base": "main", "head": "fix/1\n"})

    def test_accepts_valid_args(self) -> None:
        argv = diff.compare_argv({"repo": "owner/repo", "base": "main", "head": "fix/1"})
        self.assertEqual(
            argv,
            ["gh", "api", "-H", diff.ACCEPT_DIFF, "repos/owner/repo/compare/main...fix/1"],
        )


if __name__ == "__main__":
    unittest.main()
