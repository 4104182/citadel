from __future__ import annotations

import importlib
import sys
import types
import unittest


def _install_metrics_stub() -> None:
    if "citadel.metrics" in sys.modules:
        return
    try:
        import prometheus_client  # noqa: F401
        return
    except ModuleNotFoundError:
        pass
    metrics = types.ModuleType("citadel.metrics")
    metrics.policy_denial = lambda *_a, **_kw: None  # type: ignore[attr-defined]
    sys.modules["citadel.metrics"] = metrics


_install_metrics_stub()
authorize_mod = importlib.import_module("citadel.policy.authorize")
catalog_mod = importlib.import_module("citadel.policy.catalog")


class _AllowChecker:
    def can_call(self, *, user: str, obj: str) -> bool:
        return True

    def can_approve(self, *, agent: str, obj: str) -> bool:
        return True

    def readable_documents(self, *, user: str) -> list[str]:
        return []


class TestFourEyesWhitespace(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = {
            "restart_service": catalog_mod.ToolSpec(
                name="restart_service",
                agent="docker",
                tier="T1",
                description="restart",
                params=(),
                command="docker restart",
            )
        }

    def test_self_approval_denied_when_user_differs_only_by_whitespace(self) -> None:
        req = authorize_mod.ApprovalAuthorization(
            tenant_id="t1",
            approving_agent="reviewer",
            origin_agent="docker",
            approving_user=" alice ",
            origin_user="alice",
            tool="restart_service",
        )
        decision = authorize_mod.authorize_approval(req, _AllowChecker(), catalog=self.catalog)
        self.assertEqual(decision.outcome, "deny")
        self.assertEqual(decision.rule_id, "approval.self_approval_denied")

    def test_self_approval_denied_when_agent_differs_only_by_whitespace(self) -> None:
        req = authorize_mod.ApprovalAuthorization(
            tenant_id="t1",
            approving_agent="docker ",
            origin_agent="docker",
            approving_user="bob",
            origin_user="alice",
            tool="restart_service",
        )
        decision = authorize_mod.authorize_approval(req, _AllowChecker(), catalog=self.catalog)
        self.assertEqual(decision.outcome, "deny")
        self.assertEqual(decision.rule_id, "approval.self_approval_denied")

    def test_distinct_agent_and_user_allowed(self) -> None:
        req = authorize_mod.ApprovalAuthorization(
            tenant_id="t1",
            approving_agent="reviewer",
            origin_agent="docker",
            approving_user="bob",
            origin_user="alice",
            tool="restart_service",
        )
        decision = authorize_mod.authorize_approval(req, _AllowChecker(), catalog=self.catalog)
        self.assertEqual(decision.outcome, "allow")


if __name__ == "__main__":
    unittest.main()
