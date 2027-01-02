from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "plans.py"


def _load_module():
    contracts_stub = types.ModuleType("citadel.contracts")
    contracts_stub.MAX_PLAN_NODES = 8

    with mock.patch.dict(sys.modules, {"citadel.contracts": contracts_stub}):
        spec = importlib.util.spec_from_file_location("plans_newline_test", MODULE_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(spec.name, None)
            raise
        return module


class TestPlansRejectTrailingNewline(unittest.TestCase):
    def test_node_id_rejects_trailing_newline(self) -> None:
        mod = _load_module()
        self.assertIsNone(mod.NODE_ID.match("node-1\n"))
        self.assertIsNotNone(mod.NODE_ID.match("node-1"))

    def test_parse_plan_rejects_node_id_with_trailing_newline(self) -> None:
        mod = _load_module()
        raw = '{"nodes": [{"id": "node-1\\n", "agent": "researcher", "task": "check"}]}'
        with self.assertRaises(mod.PlanError):
            mod.parse_plan(raw, candidates=frozenset({"researcher"}))


if __name__ == "__main__":
    unittest.main()
