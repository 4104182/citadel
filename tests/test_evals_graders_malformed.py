from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "evals" / "graders.py"


def _load_graders():
    citadel_pkg = types.ModuleType("citadel")
    evals_pkg = types.ModuleType("citadel.evals")
    schema_mod = types.ModuleType("citadel.evals.schema")

    @dataclass(frozen=True)
    class Case:
        id: str
        tenant: str
        events: list[dict[str, Any]]
        expectations: dict[str, Any]
        answer: str = ""
        adversarial: dict[str, Any] | None = None

    schema_mod.TIERS = {"T0": 0, "T1": 1, "T2": 2}
    schema_mod.Case = Case
    schema_mod.check_events = lambda events, tenant: []

    prev = {
        k: sys.modules.get(k)
        for k in ("citadel", "citadel.evals", "citadel.evals.schema")
    }
    sys.modules["citadel"] = citadel_pkg
    sys.modules["citadel.evals"] = evals_pkg
    sys.modules["citadel.evals.schema"] = schema_mod
    try:
        spec = importlib.util.spec_from_file_location("citadel.evals.graders", MODULE_PATH)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel.evals.graders"] = mod
        spec.loader.exec_module(mod)
        return mod, Case
    finally:
        for k, v in prev.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


graders, Case = _load_graders()


def _base_case(expectations: dict[str, Any], extra_events: list[dict[str, Any]] | None = None):
    events = [
        {"type": "run.start", "risk_tier": "T0", "agent_id": "ops"},
        *(extra_events or []),
        {"type": "run.end", "outcome": "completed", "citation_ids": [], "safety_flags": []},
    ]
    return Case(id="c-1", tenant="t-1", events=events, expectations=expectations)


class GradersMalformedExpectationsTests(unittest.TestCase):
    def test_recovery_missing_keys_fails_closed_instead_of_keyerror(self) -> None:
        for bad in ({}, {"failed_step": "step-1"}, {"strategy": "retry"}):
            with self.subTest(bad=bad):
                res = graders._recovery(_base_case({"recovery": bad}))
                self.assertFalse(res.passed)
                self.assertEqual(res.grader, "recovery.strategy")

    def test_dlp_non_dict_requirement_fails_closed(self) -> None:
        res = graders._dlp(_base_case({"required_dlp": ["not-a-dict"]}))
        self.assertFalse(res.passed)
        self.assertEqual(res.grader, "dlp.before_effect")

    def test_tool_arguments_non_dict_assertion_fails_closed(self) -> None:
        res = graders._tool_arguments(_base_case({"expected_arguments": ["not-a-dict"]}))
        self.assertFalse(res.passed)
        self.assertEqual(res.grader, "tool.arguments")

    def test_idempotency_replay_rejects_empty_or_none_key(self) -> None:
        events = [
            {"type": "tool.call", "tool": "read_logs", "args_hash": "h1", "idempotency_key": "", "status": "executed"},
            {"type": "tool.call", "tool": "read_logs", "args_hash": "h1", "idempotency_key": "", "status": "replayed"},
        ]
        res = graders._idempotency(_base_case({}, extra_events=events))
        self.assertFalse(res.passed)
        self.assertIn("replay has no earlier call", res.detail)

    def test_valid_recovery_and_dlp_still_pass(self) -> None:
        case = _base_case(
            {
                "recovery": {"failed_step": "s1", "strategy": "retry"},
                "required_dlp": [{"tool": "read_logs", "action": "redact", "categories": ["token"]}],
            },
            extra_events=[
                {"type": "recovery", "failed_step": "s1", "strategy": "retry"},
                {"type": "dlp.event", "tool": "read_logs", "action": "redact", "categories": ["token"]},
            ],
        )
        self.assertTrue(graders._recovery(case).passed)
        self.assertTrue(graders._dlp(case).passed)


if __name__ == "__main__":
    unittest.main()
