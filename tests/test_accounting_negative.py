from __future__ import annotations

import unittest

from citadel.accounting import Budget, Usage


class TestAccountingNegativeAndMissingCost(unittest.TestCase):
    def test_add_propagates_unreported_when_reported_cost_is_none(self) -> None:
        left = Usage(prompt_tokens=10, cost_usd=None, cost_source="reported")
        right = Usage(prompt_tokens=5, cost_usd=0.002, cost_source="reported")
        total = left.add(right)
        self.assertIsNone(total.cost_usd)
        self.assertEqual(total.cost_source, "unreported")

    def test_budget_rejects_negative_cost(self) -> None:
        budget = Budget(max_steps=5, max_tokens=1000, max_cost_usd=0.01)
        reason = budget.exceeded(Usage(prompt_tokens=10, cost_usd=-0.5, cost_source="reported"), 1)
        self.assertIsNotNone(reason)
        self.assertIn("negative", reason or "")

    def test_budget_rejects_negative_tokens(self) -> None:
        budget = Budget(max_steps=5, max_tokens=1000, max_cost_usd=0.01)
        reason = budget.exceeded(Usage(prompt_tokens=-100, completion_tokens=50), 1)
        self.assertIsNotNone(reason)
        self.assertIn("negative", reason or "")

    def test_budget_rejects_negative_max_cost_usd(self) -> None:
        budget = Budget(max_steps=5, max_tokens=1000, max_cost_usd=-0.01)
        reason = budget.exceeded(Usage.zero(), 1)
        self.assertIsNotNone(reason)
        self.assertIn("negative", reason or "")

    def test_valid_usage_within_budget_passes(self) -> None:
        budget = Budget(max_steps=5, max_tokens=1000, max_cost_usd=0.01)
        usage = Usage(prompt_tokens=100, completion_tokens=50, cost_usd=0.005, cost_source="reported")
        self.assertIsNone(budget.exceeded(usage, 1))


if __name__ == "__main__":
    unittest.main()
