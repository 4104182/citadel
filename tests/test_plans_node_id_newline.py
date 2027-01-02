"""Regression tests rejecting trailing newlines in plan node IDs."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = _REPO_ROOT / "src" / "citadel" / "plans.py"


def _load_plans():
    contracts_stub = types.ModuleType("citadel.contracts")
    contracts_stub.MAX_PLAN_NODES = 8
    sys.modules.setdefault("citadel", types.ModuleType("citadel"))
    sys.modules.setdefault("citadel.contracts", contracts_stub)

    spec = importlib.util.spec_from_file_location("citadel_plans_under_test", _MODULE_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


plans = _load_plans()


class TestPlansNodeIdNewline(unittest.TestCase):
    def test_rejects_trailing_newline(self) -> None:
        with self.assertRaises(plans.PlanError):
            plans._node_id({"id": "step-1\n"}, 0)

    def test_accepts_valid_slug(self) -> None:
        self.assertEqual(plans._node_id({"id": "step-1"}, 0), "step-1")


if __name__ == "__main__":
    unittest.main()
