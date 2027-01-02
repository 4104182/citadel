"""Regression tests rejecting trailing newlines in citadel.tools.invoke."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_ALLOWLIST_PATH = _REPO_ROOT / "src" / "citadel" / "tools" / "allowlist.py"
_INVOKE_PATH = _REPO_ROOT / "src" / "citadel" / "tools" / "invoke.py"


def _load_invoke():
    pkg_citadel = types.ModuleType("citadel")
    pkg_policy = types.ModuleType("citadel.policy")
    mod_catalog = types.ModuleType("citadel.policy.catalog")
    mod_catalog.ToolSpec = object
    mod_catalog.load_catalog = lambda: {}
    pkg_tools = types.ModuleType("citadel.tools")

    sys.modules["citadel"] = pkg_citadel
    sys.modules["citadel.policy"] = pkg_policy
    sys.modules["citadel.policy.catalog"] = mod_catalog
    sys.modules["citadel.tools"] = pkg_tools

    al_spec = importlib.util.spec_from_file_location("citadel.tools.allowlist", _ALLOWLIST_PATH)
    assert al_spec is not None and al_spec.loader is not None
    al_mod = importlib.util.module_from_spec(al_spec)
    sys.modules[al_spec.name] = al_mod
    al_spec.loader.exec_module(al_mod)

    inv_spec = importlib.util.spec_from_file_location("citadel_tools_invoke_nl_test", _INVOKE_PATH)
    assert inv_spec is not None and inv_spec.loader is not None
    inv_mod = importlib.util.module_from_spec(inv_spec)
    sys.modules[inv_spec.name] = inv_mod
    inv_spec.loader.exec_module(inv_mod)
    return inv_mod


invoke = _load_invoke()


class TestInvokeTrailingNewline(unittest.TestCase):
    def test_resolve_ignores_service_with_trailing_newline(self) -> None:
        self.assertEqual(invoke._resolve({"service": "web\n"}), {"service": "web\n"})
        self.assertEqual(invoke._resolve({"service": "web"}), {"service": "citadel-web-1"})

    def test_render_rejects_value_with_trailing_newline(self) -> None:
        param = types.SimpleNamespace(name="repo", kind="positional", flag=None, max_length=64)
        with self.assertRaises(invoke.CommandDenied):
            invoke._render("repo", param, "owner/repo\n")
        self.assertEqual(invoke._render("repo", param, "owner/repo"), ["owner/repo"])

    def test_render_comparison_rejects_trailing_newline(self) -> None:
        param = types.SimpleNamespace(name="stars", kind="comparison", flag="--stars", max_length=16)
        with self.assertRaises(invoke.CommandDenied):
            invoke._render_comparison("stars", param, ">100\n")
        self.assertEqual(invoke._render_comparison("stars", param, ">100"), ["--stars", ">100"])


if __name__ == "__main__":
    unittest.main()
