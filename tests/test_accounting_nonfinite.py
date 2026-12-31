"""Regression tests for non-finite cost handling in Budget.exceeded()."""

from __future__ import annotations

import pytest

from citadel.accounting import Budget, Usage


@pytest.mark.parametrize("bad_cost", [float("nan"), float("inf"), float("-inf")])
def test_budget_exceeded_rejects_nonfinite_cost(bad_cost: float) -> None:
    budget = Budget(max_cost_usd=0.01)
    usage = Usage(cost_usd=bad_cost, cost_source="reported")

    reason = budget.exceeded(usage, steps=1)

    assert reason is not None
    assert "not finite" in reason


def test_budget_exceeded_allows_finite_cost_within_limit() -> None:
    budget = Budget(max_cost_usd=0.01)
    usage = Usage(cost_usd=0.005, cost_source="reported")

    assert budget.exceeded(usage, steps=1) is None


def test_budget_exceeded_flags_finite_cost_over_limit() -> None:
    budget = Budget(max_cost_usd=0.01)
    usage = Usage(cost_usd=0.02, cost_source="reported")

    reason = budget.exceeded(usage, steps=1)

    assert reason == "cost=0.020000 > max_cost_usd=0.01"
