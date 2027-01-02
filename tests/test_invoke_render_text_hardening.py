"""Regression tests for control chars and option injection in invoke._render_text."""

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

    saved = {
        k: sys.modules.get(k)
        for k in (
            "citadel",
            "citadel.policy",
            "citadel.policy.catalog",
            "citadel.tools",
            "citadel.tools.allowlist",
        )
    }
    try:
        sys.modules["citadel"] = pkg_citadel
        sys.modules["citadel.policy"] = pkg_policy
        sys.modules["citadel.policy.catalog"] = mod_catalog
        sys.modules["citadel.tools"] = pkg_tools

        al_spec = importlib.util.spec_from_file_location("citadel.tools.allowlist", _ALLOWLIST_PATH)
        assert al_spec is not None and al_spec.loader is not None
        al_mod = importlib.util.module_from_spec(al_spec)
        sys.modules[al_spec.name] = al_mod
        al_spec.loader.exec_module(al_mod)

        inv_spec = importlib.util.spec_from_file_location(
            "citadel_tools_invoke_text_hardening_test", _INVOKE_PATH
        )
        assert inv_spec is not None and inv_spec.loader is not None
        inv_mod = importlib.util.module_from_spec(inv_spec)
        sys.modules[inv_spec.name] = inv_mod
        inv_spec.loader.exec_module(inv_mod)
        return inv_mod
    finally:
        for k, prev in saved.items():
            if prev is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = prev


invoke = _load_invoke()


class TestInvokeRenderTextHardening(unittest.TestCase):
    def test_valid_positional_and_flag_text_accepted(self) -> None:
        pos = types.SimpleNamespace(name="query", kind="text", flag=None, max_length=120)
        flagged = types.SimpleNamespace(name="title", kind="text", flag="--title", max_length=120)
        self.assertEqual(invoke._render_text("query", pos, "def main"), ["def main"])
        self.assertEqual(
            invoke._render_text("title", flagged, "- leading dash title"),
            ["--title", "- leading dash title"],
        )

    def test_positional_text_rejects_leading_dash_option_injection(self) -> None:
        pos = types.SimpleNamespace(name="query", kind="text", flag=None, max_length=120)
        for bad in ("--web", "-R", "--limit 999", "-"):
            with self.subTest(value=bad):
                with self.assertRaises(invoke.CommandDenied):
                    invoke._render_text("query", pos, bad)

    def test_text_rejects_c1_control_characters(self) -> None:
        pos = types.SimpleNamespace(name="query", kind="text", flag=None, max_length=120)
        for bad in ("foo\x80bar", "foo\x85bar", "foo\x9b31mbar", "foo\x9fbar"):
            with self.subTest(value=bad):
                with self.assertRaises(invoke.CommandDenied):
                    invoke._render_text("query", pos, bad)


if __name__ == "__main__":
    unittest.main()
