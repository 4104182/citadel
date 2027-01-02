from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "operator" / "diff.py"


def _load_module():
    tools_stub = types.ModuleType("citadel.tools")
    tools_stub.CommandDenied = RuntimeError
    tools_stub.match = lambda *a, **kw: None

    bounds_stub = types.ModuleType("citadel.tools.bounds")
    bounds_stub.DEFAULT_OUTPUT_LIMIT = 1024
    bounds_stub.bound = lambda text, limit: types.SimpleNamespace(text=text[:limit])

    with mock.patch.dict(
        sys.modules,
        {"citadel.tools": tools_stub, "citadel.tools.bounds": bounds_stub},
    ):
        spec = importlib.util.spec_from_file_location("operator_diff_newline_test", MODULE_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(spec.name, None)
            raise
        return module


class TestOperatorDiffRejectTrailingNewline(unittest.TestCase):
    def test_rejects_trailing_newline_in_repo(self) -> None:
        mod = _load_module()
        with self.assertRaises(mod.DiffUnavailable):
            mod.compare_argv({"repo": "owner/repo\n", "base": "main", "head": "fix"})

    def test_rejects_trailing_newline_in_base_and_head(self) -> None:
        mod = _load_module()
        with self.assertRaises(mod.DiffUnavailable):
            mod.compare_argv({"repo": "owner/repo", "base": "main\n", "head": "fix"})
        with self.assertRaises(mod.DiffUnavailable):
            mod.compare_argv({"repo": "owner/repo", "base": "main", "head": "fix\n"})

    def test_allows_clean_repo_and_refs(self) -> None:
        mod = _load_module()
        argv = mod.compare_argv({"repo": "owner/repo", "base": "main", "head": "fix-1"})
        self.assertEqual(argv[-1], "repos/owner/repo/compare/main...fix-1")


if __name__ == "__main__":
    unittest.main()
