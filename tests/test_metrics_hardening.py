import math
import sys
import types
import unittest
from http import HTTPStatus
from pathlib import Path
from unittest import mock

SRC = str(Path(__file__).resolve().parent.parent / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


class _FakeChild:
    def __init__(self, parent, labels):
        self._parent = parent
        self._labels = labels

    def inc(self, amount=1):
        self._parent.increments.append((self._labels, amount))


class _FakeCounter:
    def __init__(self, *args, **kwargs):
        self.increments = []

    def labels(self, **kwargs):
        return _FakeChild(self, tuple(sorted(kwargs.items())))

    def inc(self, amount=1):
        self.increments.append(((), amount))


class _FakeHistogram(_FakeCounter):
    def observe(self, value):
        self.increments.append(((), value))


def _load_metrics():
    stubs = {}
    if "prometheus_client" not in sys.modules:
        pc = types.ModuleType("prometheus_client")
        pc.Counter = _FakeCounter
        pc.Histogram = _FakeHistogram
        pc.generate_latest = lambda _reg: b""
        core = types.ModuleType("prometheus_client.core")
        core.CollectorRegistry = lambda **_kw: object()
        expo = types.ModuleType("prometheus_client.exposition")
        expo.CONTENT_TYPE_LATEST = "text/plain; version=0.0.4; charset=utf-8"
        for name, mod in (
            ("prometheus_client", pc),
            ("prometheus_client.core", core),
            ("prometheus_client.exposition", expo),
        ):
            stubs[name] = mod
            sys.modules[name] = mod
    try:
        from citadel import metrics

        return metrics
    finally:
        for name in stubs:
            sys.modules.pop(name, None)


metrics = _load_metrics()


class TestMetricsHardening(unittest.TestCase):
    def setUp(self):
        metrics.MODEL_TOKENS.increments.clear()
        metrics.MODEL_COST_REPORTED.increments.clear()
        metrics.MODEL_COST_UNREPORTED.increments.clear()
        metrics.MODEL_COST_USD.increments.clear()

    def test_model_usage_ignores_non_finite_and_bool_token_counts(self):
        for bad in (float("nan"), float("inf"), float("-inf"), True, False):
            metrics.MODEL_TOKENS.increments.clear()
            metrics.model_usage(
                prompt_tokens=bad,
                completion_tokens=bad,
                cost_usd=None,
                cost_source="unreported",
            )
            for _labels, amount in metrics.MODEL_TOKENS.increments:
                self.assertTrue(
                    math.isfinite(amount) and not isinstance(amount, bool) and amount == 0,
                    msg=f"bad={bad!r} produced increment={amount!r}",
                )

    def test_check_scrape_auth_fails_closed_on_whitespace_token(self):
        with mock.patch.object(metrics, "_scrape_token", return_value="   \t\n"):
            with self.assertRaises(metrics.ScrapeRefused) as ctx:
                metrics.check_scrape_auth("Bearer anything")
            self.assertEqual(ctx.exception.status, HTTPStatus.SERVICE_UNAVAILABLE)

    def test_check_scrape_auth_accepts_valid_token_with_surrounding_whitespace(self):
        with mock.patch.object(metrics, "_scrape_token", return_value=" secret-tok \n"):
            metrics.check_scrape_auth("Bearer secret-tok")


if __name__ == "__main__":
    unittest.main()
