from __future__ import annotations

import pathlib
import sys
import unittest

_SRC_ROOT = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))

from citadel.ratelimit import RunBudget


class TestRunBudgetBucketEviction(unittest.TestCase):
    def test_idle_buckets_are_evicted_once_fully_refilled(self) -> None:
        now = [0.0]
        budget = RunBudget(2, max_buckets=2, clock=lambda: now[0])
        self.assertIsNone(budget.take("t1", "u1"))
        self.assertIsNone(budget.take("t1", "u2"))
        self.assertEqual(len(budget._buckets), 2)

        # Advance past full refill window so both idle buckets can be evicted.
        now[0] = 61.0
        self.assertIsNone(budget.take("t1", "u3"))
        self.assertEqual(list(budget._buckets.keys()), [("t1", "u3")])

    def test_active_buckets_fail_closed_at_max_capacity(self) -> None:
        now = [10.0]
        budget = RunBudget(1, max_buckets=2, clock=lambda: now[0])
        self.assertIsNone(budget.take("t1", "u1"))
        self.assertIsNone(budget.take("t1", "u2"))

        wait = budget.take("t1", "u3")
        self.assertIsNotNone(wait)
        self.assertGreater(wait, 0.0)
        self.assertEqual(len(budget._buckets), 2)
        self.assertNotIn(("t1", "u3"), budget._buckets)

    def test_invalid_max_buckets_is_rejected(self) -> None:
        for bad in (0, -1, True, False):
            with self.subTest(max_buckets=bad):
                with self.assertRaises(ValueError):
                    RunBudget(1, max_buckets=bad)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
