from __future__ import annotations

import sys
import types
import unittest


def _ensure_stubs() -> None:
    if "prometheus_client" in sys.modules:
        return
    prom = types.ModuleType("prometheus_client")
    prom.__path__ = []

    class _Metric:
        def __init__(self, *args, **kwargs):
            pass

        def labels(self, *args, **kwargs):
            return self

        def inc(self, *args, **kwargs):
            pass

        def observe(self, *args, **kwargs):
            pass

        def set(self, *args, **kwargs):
            pass

    prom.Counter = _Metric
    prom.Gauge = _Metric
    prom.Histogram = _Metric
    prom.CollectorRegistry = _Metric
    prom.generate_latest = lambda *a, **kw: b""
    prom.CONTENT_TYPE_LATEST = "text/plain"
    prom_core = types.ModuleType("prometheus_client.core")
    prom_core.CollectorRegistry = _Metric
    prom_exp = types.ModuleType("prometheus_client.exposition")
    prom_exp.CONTENT_TYPE_LATEST = "text/plain"
    prom_exp.generate_latest = lambda *a, **kw: b""
    sys.modules["prometheus_client"] = prom
    sys.modules["prometheus_client.core"] = prom_core
    sys.modules["prometheus_client.exposition"] = prom_exp


_ensure_stubs()

from citadel.model.loop import run_agent  # noqa: E402
from citadel.model.scripted import ScriptedClient  # noqa: E402
from citadel.model.types import Reply, RequestedTool, Usage  # noqa: E402
from citadel.policy import Decision  # noqa: E402


class TestModelLoopUnserializableToolArgs(unittest.TestCase):
    def _run_with_args(self, bad_args):
        client = ScriptedClient(
            [
                Reply(
                    content="",
                    tools=(RequestedTool(name="inspect_containers", arguments=bad_args, call_id="c1"),),
                    usage=Usage.zero(),
                    model="scripted",
                    latency_ms=1,
                )
            ]
        )
        executed: list[str] = []
        traj = run_agent(
            complete=client.complete,
            messages=[{"role": "user", "content": "status"}],
            authorize=lambda tool: Decision(outcome="allow", rule_id="ok", reason="ok", tier="T0"),
            execute=lambda name, args: (executed.append(name) or "ok"),
            gate=lambda text, surface: text,
        )
        return traj, executed

    def test_refuses_nan_argument_without_executing(self) -> None:
        traj, executed = self._run_with_args({"limit": float("nan")})
        self.assertEqual(traj.outcome, "refused")
        self.assertEqual(executed, [])
        self.assertEqual(traj.events()[-1], "run.end")

    def test_refuses_non_json_serializable_argument_without_executing(self) -> None:
        traj, executed = self._run_with_args({"bad": object()})
        self.assertEqual(traj.outcome, "refused")
        self.assertEqual(executed, [])
        self.assertEqual(traj.events()[-1], "run.end")


if __name__ == "__main__":
    unittest.main()
