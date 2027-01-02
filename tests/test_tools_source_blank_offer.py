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
        def __init__(self, *a, **kw):
            pass

        def labels(self, *a, **kw):
            return self

        def inc(self, *a, **kw):
            pass

        def observe(self, *a, **kw):
            pass

        def set(self, *a, **kw):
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

from citadel.tools.source import SourceRefused, ToolOffer, assemble  # noqa: E402


class _FakeSource:
    def __init__(self, name: str, offers: tuple[ToolOffer, ...]) -> None:
        self.name = name
        self._offers = offers

    def discover(self) -> tuple[ToolOffer, ...]:
        return self._offers

    def invoke(self, offer: ToolOffer, arguments):
        return {}


class TestToolsSourceBlankOffer(unittest.TestCase):
    def test_rejects_blank_offer_name_or_tool(self) -> None:
        for bad in (
            ToolOffer(name="", tool="inspect_container", digest="d"),
            ToolOffer(name="   ", tool="inspect_container", digest="d"),
            ToolOffer(name="srv/inspect_container", tool="", digest="d"),
            ToolOffer(name="srv/inspect_container", tool="   ", digest="d"),
        ):
            with self.subTest(offer=bad):
                with self.assertRaises(SourceRefused):
                    assemble([_FakeSource("srv", (bad,))])

    def test_accepts_valid_offer(self) -> None:
        good = ToolOffer(name="srv/inspect_container", tool="inspect_container", digest="d")
        self.assertEqual(assemble([_FakeSource("srv", (good,))]), {good.name: good})


if __name__ == "__main__":
    unittest.main()
