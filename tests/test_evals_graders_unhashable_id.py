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
graders = importlib.import_module("citadel.evals.graders")
schema = importlib.import_module("citadel.evals.schema")


def _case(events: list[dict[str, object]]) -> object:
    return schema.Case(
        id="c1",
        version="1",
        tenant="t1",
        prompt="test",
        events=events,
        answer="ok",
        expectations={},
        adversarial=None,
        judge={},
    )


class TestGradersUnhashableNodeId(unittest.TestCase):
    def test_unhashable_plan_created_node_id_fails_grade_cleanly(self) -> None:
        case = _case([
            {"type": "plan.created", "nodes": [{"id": ["bad"], "agent": "docker"}]},
        ])
        result = graders._plan_nodes(case)
        self.assertFalse(result.passed)
        self.assertIn("invalid node id", result.detail)

    def test_unhashable_plan_step_node_id_fails_grade_cleanly(self) -> None:
        case = _case([
            {"type": "plan.created", "nodes": [{"id": "n1", "agent": "docker"}]},
            {"type": "plan.step", "node_id": {"bad": 1}, "agent": "docker"},
        ])
        result = graders._plan_nodes(case)
        self.assertFalse(result.passed)
        self.assertIn("invalid node_id", result.detail)

    def test_valid_plan_passes(self) -> None:
        case = _case([
            {"type": "plan.created", "nodes": [{"id": "n1", "agent": "docker"}]},
            {"type": "plan.step", "node_id": "n1", "agent": "docker"},
        ])
        result = graders._plan_nodes(case)
        self.assertTrue(result.passed)


if __name__ == "__main__":
    unittest.main()
