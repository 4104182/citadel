from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "routing.py"


def _load_module():
    agents_stub = types.ModuleType("citadel.agents")
    agents_stub.pack_names = lambda: frozenset({"researcher"})

    with mock.patch.dict(sys.modules, {"citadel.agents": agents_stub}):
        spec = importlib.util.spec_from_file_location("routing_newline_test", MODULE_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(spec.name, None)
            raise
        return module


class TestRoutingRuleIdRejectTrailingNewline(unittest.TestCase):
    def test_rule_id_pattern_rejects_trailing_newline(self) -> None:
        mod = _load_module()
        self.assertIsNone(mod.RULE_ID.match("rule.one\n"))
        self.assertIsNotNone(mod.RULE_ID.match("rule.one"))


if __name__ == "__main__":
    unittest.main()
