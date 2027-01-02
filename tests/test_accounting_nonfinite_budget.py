"""Regression tests for non-finite max_cost_usd in Budget.exceeded()."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "accounting.py"
_SPEC = importlib.util.spec_from_file_location("citadel_accounting_test_nonfinite", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

Budget = _MOD.Budget
Usage = _MOD.Usage


class TestBudgetNonFiniteMaxCost(unittest.TestCase):
    def test_finite_max_cost_enforced(self) -> None:
        budget = Budget(max_cost_usd=0.01)
        self.assertIsNone(budget.exceeded(Usage(cost_usd=0.005, cost_source="reported"), 1))
        reason = budget.exceeded(Usage(cost_usd=0.02, cost_source="reported"), 1)
        self.assertIsNotNone(reason)
        self.assertIn("cost=0.020000 > max_cost_usd=0.01", reason)

    def test_nan_max_cost_fails_closed(self) -> None:
        budget = Budget(max_cost_usd=float("nan"))
        for usage in (
            Usage(cost_usd=999.0, cost_source="reported"),
            Usage(cost_usd=None, cost_source="unreported"),
        ):
            with self.subTest(cost_usd=usage.cost_usd):
                reason = budget.exceeded(usage, 1)
                self.assertIsNotNone(reason)
                self.assertIn("is not finite", reason)

    def test_inf_max_cost_fails_closed(self) -> None:
        for max_cost in (float("inf"), float("-inf")):
            with self.subTest(max_cost_usd=max_cost):
                budget = Budget(max_cost_usd=max_cost)
                reason = budget.exceeded(Usage(cost_usd=0.0, cost_source="reported"), 1)
                self.assertIsNotNone(reason)
                self.assertIn("is not finite", reason)


if __name__ == "__main__":
    unittest.main()
