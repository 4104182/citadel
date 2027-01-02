from __future__ import annotations

import pathlib
import sys
import unittest

_SRC_ROOT = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))

from citadel.accounting import Budget, Usage


class TestBudgetNegativeAndBoolValidation(unittest.TestCase):
    def test_negative_cost_fails_closed(self) -> None:
        budget = Budget(max_cost_usd=0.01)
        reason = budget.exceeded(Usage(cost_usd=-0.5, cost_source="reported"), 1)
        self.assertIsNotNone(reason)
        self.assertIn("invalid", reason)

    def test_negative_steps_fails_closed(self) -> None:
        budget = Budget(max_cost_usd=0.01)
        reason = budget.exceeded(Usage(cost_usd=0.0, cost_source="reported"), -1)
        self.assertIsNotNone(reason)
        self.assertIn("invalid", reason)

    def test_bool_steps_and_cost_fail_closed(self) -> None:
        budget = Budget(max_cost_usd=0.01)
        self.assertIsNotNone(budget.exceeded(Usage(cost_usd=0.0, cost_source="reported"), True))  # type: ignore[arg-type]
        self.assertIsNotNone(budget.exceeded(Usage(cost_usd=False, cost_source="reported"), 1))  # type: ignore[arg-type]
        self.assertIsNotNone(
            Budget(max_cost_usd=True).exceeded(Usage(cost_usd=0.0, cost_source="reported"), 1)  # type: ignore[arg-type]
        )

    def test_valid_zero_and_positive_values_pass(self) -> None:
        budget = Budget(max_cost_usd=0.01)
        self.assertIsNone(budget.exceeded(Usage(cost_usd=0.0, cost_source="reported"), 0))
        self.assertIsNone(budget.exceeded(Usage(cost_usd=0.005, cost_source="reported"), 1))


if __name__ == "__main__":
    unittest.main()
