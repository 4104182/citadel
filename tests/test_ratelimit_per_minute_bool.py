from __future__ import annotations

import pathlib
import sys
import unittest

_SRC_ROOT = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))

from citadel.ratelimit import RunBudget


class RunBudgetPerMinuteValidationTests(unittest.TestCase):
    def test_valid_positive_int_is_accepted(self) -> None:
        budget = RunBudget(5, clock=lambda: 100.0)
        self.assertIsNone(budget.take("t1", "u1"))

    def test_bool_true_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            RunBudget(True)  # type: ignore[arg-type]

    def test_bool_false_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            RunBudget(False)  # type: ignore[arg-type]

    def test_zero_and_negative_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            RunBudget(0)
        with self.assertRaises(ValueError):
            RunBudget(-3)


if __name__ == "__main__":
    unittest.main()
