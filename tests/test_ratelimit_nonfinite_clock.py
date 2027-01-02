"""Regression tests for non-finite clock values in RunBudget.take()."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "ratelimit.py"
_SPEC = importlib.util.spec_from_file_location("citadel_ratelimit_test_clock", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

RunBudget = _MOD.RunBudget


class TestRunBudgetNonFiniteClock(unittest.TestCase):
    def test_finite_clock_works_normally(self) -> None:
        now = [10.0]
        budget = RunBudget(1, clock=lambda: now[0])
        self.assertIsNone(budget.take("t1", "u1"))
        wait = budget.take("t1", "u1")
        self.assertIsNotNone(wait)
        self.assertAlmostEqual(wait, 60.0)

    def test_nan_clock_is_rejected_without_corrupting_bucket(self) -> None:
        readings = iter([10.0, float("nan"), 11.0])
        budget = RunBudget(1, clock=lambda: next(readings))
        self.assertIsNone(budget.take("t1", "u1"))
        with self.assertRaises(ValueError):
            budget.take("t1", "u1")
        wait = budget.take("t1", "u1")
        self.assertIsNotNone(wait)
        self.assertGreater(wait, 50.0)

    def test_inf_clock_is_rejected(self) -> None:
        for bad in (float("inf"), float("-inf")):
            with self.subTest(clock_value=bad):
                budget = RunBudget(1, clock=lambda v=bad: v)
                with self.assertRaises(ValueError):
                    budget.take("t1", "u1")


if __name__ == "__main__":
    unittest.main()
