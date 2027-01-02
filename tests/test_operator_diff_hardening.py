import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = _REPO_ROOT / "src" / "citadel" / "operator" / "diff.py"


def _load_diff():
    tools_stub = types.ModuleType("citadel.tools")
    tools_stub.CommandDenied = type("CommandDenied", (Exception,), {})
    tools_stub.match = lambda argv, agent: types.SimpleNamespace(output_limit=65_536)

    bounds_stub = types.ModuleType("citadel.tools.bounds")
    bounds_stub.DEFAULT_OUTPUT_LIMIT = 65_536
    bounds_stub.bound = lambda text, limit=65_536: types.SimpleNamespace(text=text)

    saved = {}
    for name, mod in (
        ("citadel", types.ModuleType("citadel")),
        ("citadel.tools", tools_stub),
        ("citadel.tools.bounds", bounds_stub),
    ):
        saved[name] = sys.modules.get(name)
        sys.modules[name] = mod
    try:
        spec = importlib.util.spec_from_file_location("citadel_operator_diff_hardening", _MODULE_PATH)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for name, prev in saved.items():
            if prev is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = prev


diff = _load_diff()


class TestOperatorDiffHardening(unittest.TestCase):
    def test_ref_rejects_leading_slash_double_slash_and_dot_lock(self) -> None:
        for bad in ("/main", "fix//1", "main.lock", "fix/a/.hidden"):
            with self.subTest(bad=bad):
                with self.assertRaises(diff.DiffUnavailable):
                    diff.compare_argv({"repo": "owner/repo", "base": "main", "head": bad})

    def test_ref_accepts_valid_branch_and_fork_ref(self) -> None:
        for good in ("main", "fix/issue-123", "release/v1.2.3", "alice:fix/branch"):
            with self.subTest(good=good):
                argv = diff.compare_argv({"repo": "owner/repo", "base": "main", "head": good})
                self.assertEqual(argv[-1], f"repos/owner/repo/compare/main...{good}")

    def test_compare_wraps_permission_error_as_diff_unavailable(self) -> None:
        runner_stub = types.ModuleType("citadel.tools.runner")
        runner_stub.run = mock.Mock(side_effect=PermissionError("permission denied"))
        tools_stub = types.ModuleType("citadel.tools")
        tools_stub.CommandDenied = type("CommandDenied", (Exception,), {})
        tools_stub.match = lambda argv, agent: types.SimpleNamespace(output_limit=65_536)
        with mock.patch.dict(
            sys.modules,
            {"citadel.tools": tools_stub, "citadel.tools.runner": runner_stub},
        ):
            with mock.patch.object(diff, "match", tools_stub.match):
                with self.assertRaises(diff.DiffUnavailable):
                    diff._compare({"repo": "owner/repo", "base": "main", "head": "fix/1"})


if __name__ == "__main__":
    unittest.main()
