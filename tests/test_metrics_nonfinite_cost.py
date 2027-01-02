from __future__ import annotations

import importlib.util
import math
import sys
import types
import unittest
from pathlib import Path


def _load_metrics() -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "metrics.py"
    name = "_citadel_metrics_nonfinite_test_mod"

    saved: dict[str, types.ModuleType | None] = {}
    names = [
        "prometheus_client",
        "prometheus_client.core",
        "prometheus_client.exposition",
        "citadel",
        "citadel.env",
        name,
    ]
    for mod_name in names:
        saved[mod_name] = sys.modules.get(mod_name)

    try:
        class _FakeMetric:
            def __init__(self, *args, **kwargs) -> None:
                self.total = 0.0
                self.children: dict[tuple[tuple[str, str], ...], _FakeMetric] = {}

            def labels(self, **kwargs) -> _FakeMetric:
                key = tuple(sorted(kwargs.items()))
                if key not in self.children:
                    self.children[key] = _FakeMetric()
                return self.children[key]

            def inc(self, amount: float = 1.0) -> None:
                self.total += amount

            def observe(self, amount: float) -> None:
                self.total += amount

        prom = types.ModuleType("prometheus_client")
        prom.Counter = _FakeMetric
        prom.Histogram = _FakeMetric
        prom.generate_latest = lambda reg: b""
        prom_core = types.ModuleType("prometheus_client.core")
        prom_core.CollectorRegistry = lambda **kwargs: object()
        prom_exp = types.ModuleType("prometheus_client.exposition")
        prom_exp.CONTENT_TYPE_LATEST = "text/plain"

        pkg_citadel = types.ModuleType("citadel")
        mod_env = types.ModuleType("citadel.env")
        mod_env.optional_secret = lambda key: ""

        sys.modules["prometheus_client"] = prom
        sys.modules["prometheus_client.core"] = prom_core
        sys.modules["prometheus_client.exposition"] = prom_exp
        sys.modules["citadel"] = pkg_citadel
        sys.modules["citadel.env"] = mod_env

        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for mod_name, old in saved.items():
            if old is None:
                sys.modules.pop(mod_name, None)
            else:
                sys.modules[mod_name] = old


class TestMetricsNonFiniteCost(unittest.TestCase):
    def test_model_usage_ignores_non_finite_cost(self) -> None:
        for bad in (math.inf, -math.inf, math.nan):
            with self.subTest(bad=bad):
                mod = _load_metrics()
                mod.model_usage(
                    prompt_tokens=10,
                    completion_tokens=5,
                    cost_usd=bad,
                    cost_source="reported",
                )
                self.assertEqual(mod.MODEL_COST_USD.total, 0.0)
                self.assertEqual(mod.MODEL_COST_REPORTED.total, 0.0)
                self.assertEqual(mod.MODEL_COST_UNREPORTED.total, 1.0)

    def test_model_usage_records_finite_positive_cost(self) -> None:
        mod = _load_metrics()
        mod.model_usage(
            prompt_tokens=10,
            completion_tokens=5,
            cost_usd=0.25,
            cost_source="reported",
        )
        self.assertEqual(mod.MODEL_COST_USD.total, 0.25)
        self.assertEqual(mod.MODEL_COST_REPORTED.total, 1.0)
        self.assertEqual(mod.MODEL_COST_UNREPORTED.total, 0.0)


if __name__ == "__main__":
    unittest.main()
