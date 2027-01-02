"""Regression tests for tool_turn truncation and content_flags in citadel.workflows.payloads."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"


def _load_payloads() -> types.ModuleType:
    saved = {
        name: sys.modules.get(name)
        for name in ("citadel", "citadel.contracts")
    }
    try:
        citadel_pkg = types.ModuleType("citadel")
        citadel_pkg.__path__ = [str(_SRC / "citadel")]
        sys.modules["citadel"] = citadel_pkg

        contracts_stub = types.ModuleType("citadel.contracts")
        contracts_stub.UNTRUSTED = "untrusted_external"
        sys.modules["citadel.contracts"] = contracts_stub

        spec = importlib.util.spec_from_file_location(
            "citadel_workflows_payloads_under_test",
            _SRC / "citadel" / "workflows" / "payloads.py",
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for name, previous in saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous


payloads = _load_payloads()


class WorkflowsPayloadsToolTurnTests(unittest.TestCase):
    def test_tool_turn_long_requested_never_negative_slices_detail(self) -> None:
        huge_requested = "x" * (payloads.TOOL_TURN_CHARS + 50)
        detail = "SECRET_OR_LONG_BODY_" * 200
        turn = payloads.tool_turn({"detail": detail}, requested=huge_requested)
        # Detail must be completely omitted when the frame itself exhausts the budget.
        self.assertNotIn("SECRET_OR_LONG_BODY_", turn["content"])

    def test_tool_turn_recognizes_tuple_and_set_untrusted_flags(self) -> None:
        for flags in (
            ("untrusted_external",),
            {"untrusted_external"},
            frozenset({"untrusted_external"}),
        ):
            with self.subTest(flags=flags):
                turn = payloads.tool_turn({"detail": "hello", "content_flags": flags})
                self.assertIn("untrusted_external", turn["content"])

    def test_tool_turn_ignores_string_content_flags(self) -> None:
        turn = payloads.tool_turn({"detail": "hello", "content_flags": "untrusted_external"})
        self.assertNotIn("untrusted_external", turn["content"])


if __name__ == "__main__":
    unittest.main()
