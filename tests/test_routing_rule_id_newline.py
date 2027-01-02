"""Regression tests rejecting trailing newlines in routing rule IDs."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = _REPO_ROOT / "src" / "citadel" / "routing.py"


def _load_routing():
    skills_stub = types.ModuleType("citadel.skills")
    skills_stub.pack_names = lambda: frozenset()
    sys.modules.setdefault("citadel", types.ModuleType("citadel"))
    sys.modules.setdefault("citadel.skills", skills_stub)

    spec = importlib.util.spec_from_file_location("citadel_routing_under_test", _MODULE_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


routing = _load_routing()


class TestRoutingRuleIdNewline(unittest.TestCase):
    def test_rejects_trailing_newline(self) -> None:
        with self.assertRaises(routing.RoutingError):
            routing._rule_id("rule-1\n")

    def test_accepts_valid_slug(self) -> None:
        self.assertEqual(routing._rule_id("rule-1"), "rule-1")


if __name__ == "__main__":
    unittest.main()
