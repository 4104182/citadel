from __future__ import annotations

import importlib
import math
import sys
import types
import unittest


def _install_prometheus_stub() -> None:
    if "prometheus_client" in sys.modules:
        return
    try:
        import prometheus_client  # noqa: F401
        return
    except ModuleNotFoundError:
        pass

    class _Counter:
        def __init__(self, name: str, _doc: str, labelnames: list[str] = (), **_kw: object) -> None:
            self.name = name
            self.value = 0.0
            self.children: dict[tuple[str, ...], _Counter] = {}
            self._labelnames = tuple(labelnames)

        def labels(self, **kwargs: str) -> _Counter:
            key = tuple(kwargs[k] for k in self._labelnames)
            return self.children.setdefault(key, _Counter(self.name, ""))

        def inc(self, amount: float = 1.0) -> None:
            self.value += amount

    class _Histogram:
        def __init__(self, name: str, _doc: str, labelnames: list[str] = (), **_kw: object) -> None:
            self.name = name
            self.observations: list[float] = []
            self.children: dict[tuple[str, ...], _Histogram] = {}
            self._labelnames = tuple(labelnames)

        def labels(self, **kwargs: str) -> _Histogram:
            key = tuple(kwargs[k] for k in self._labelnames)
            return self.children.setdefault(key, _Histogram(self.name, ""))

        def observe(self, amount: float) -> None:
            self.observations.append(amount)

    class _Registry:
        def __init__(self, **_kw: object) -> None:
            pass

    prom = types.ModuleType("prometheus_client")
    prom.Counter = _Counter  # type: ignore[attr-defined]
    prom.Histogram = _Histogram  # type: ignore[attr-defined]
    prom.generate_latest = lambda _reg: b""  # type: ignore[attr-defined]

    core = types.ModuleType("prometheus_client.core")
    core.CollectorRegistry = _Registry  # type: ignore[attr-defined]

    expo = types.ModuleType("prometheus_client.exposition")
    expo.CONTENT_TYPE_LATEST = "text/plain"  # type: ignore[attr-defined]

    sys.modules["prometheus_client"] = prom
    sys.modules["prometheus_client.core"] = core
    sys.modules["prometheus_client.exposition"] = expo


_install_prometheus_stub()
metrics = importlib.import_module("citadel.metrics")


class TestMetricsNonFiniteGuard(unittest.TestCase):
    def test_model_usage_ignores_nonfinite_and_bool_cost(self) -> None:
        before_usd = metrics.MODEL_COST_USD.value
        before_unreported = metrics.MODEL_COST_UNREPORTED.value
        before_reported = metrics.MODEL_COST_REPORTED.value

        for bad in (float("inf"), float("-inf"), float("nan"), True, False):
            metrics.model_usage(
                prompt_tokens=1,
                completion_tokens=1,
                cost_usd=bad,  # type: ignore[arg-type]
                cost_source="reported",
            )

        self.assertTrue(math.isfinite(metrics.MODEL_COST_USD.value))
        self.assertEqual(metrics.MODEL_COST_USD.value, before_usd)
        self.assertEqual(metrics.MODEL_COST_REPORTED.value, before_reported)
        self.assertEqual(metrics.MODEL_COST_UNREPORTED.value, before_unreported + 5)

    def test_approval_decision_ignores_nonfinite_and_bool_seconds(self) -> None:
        hist = metrics.APPROVAL_WAIT.labels(decision="approved")
        before = len(hist.observations)

        for bad in (float("inf"), float("-inf"), float("nan"), True, False):
            metrics.approval_decision("approved", bad)  # type: ignore[arg-type]

        self.assertEqual(len(hist.observations), before)


if __name__ == "__main__":
    unittest.main()
