from __future__ import annotations

import json
import sys
import types
import unittest


def _ensure_stubs() -> None:
    if "temporalio" not in sys.modules:
        temp = types.ModuleType("temporalio")
        act = types.ModuleType("temporalio.activity")
        act.defn = lambda fn: fn
        temp.activity = act
        sys.modules["temporalio"] = temp
        sys.modules["temporalio.activity"] = act

    if "prometheus_client" not in sys.modules:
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

    if "psycopg" not in sys.modules:
        psy = types.ModuleType("psycopg")
        psy.__path__ = []
        psy.connect = lambda *a, **kw: None
        psy_types = types.ModuleType("psycopg.types")
        psy_types.__path__ = []
        psy_json = types.ModuleType("psycopg.types.json")
        psy_json.Jsonb = lambda obj: obj
        sys.modules["psycopg"] = psy
        sys.modules["psycopg.types"] = psy_types
        sys.modules["psycopg.types.json"] = psy_json

    if "citadel.policy.openfga" not in sys.modules:
        ofga = types.ModuleType("citadel.policy.openfga")
        ofga.TOKEN_ENV = "OPENFGA_TOKEN"
        ofga.build_checker = lambda *a, **kw: None
        sys.modules["citadel.policy.openfga"] = ofga

    if "citadel.telemetry" not in sys.modules:
        tel = types.ModuleType("citadel.telemetry")
        tel.record_span = lambda *a, **kw: None
        sys.modules["citadel.telemetry"] = tel


_ensure_stubs()

from citadel.workflows.model_step import _gate_decision  # noqa: E402


class TestGateDecisionUnhashable(unittest.TestCase):
    def test_unhashable_decision_fails_closed_with_skip(self) -> None:
        for payload in (
            {"decision": ["run"], "reason": "go"},
            {"decision": {"nested": "run"}, "reason": "go"},
        ):
            with self.subTest(payload=payload):
                decision, reason = _gate_decision(json.dumps(payload))
                self.assertEqual(decision, "skip")
                self.assertTrue(reason)

    def test_non_string_reply_fails_closed_with_skip(self) -> None:
        decision, reason = _gate_decision(None)  # type: ignore[arg-type]
        self.assertEqual(decision, "skip")
        self.assertTrue(reason)

    def test_valid_run_decision_passes(self) -> None:
        decision, reason = _gate_decision(json.dumps({"decision": "run", "reason": "  ok  "}))
        self.assertEqual(decision, "run")
        self.assertEqual(reason, "ok")


if __name__ == "__main__":
    unittest.main()
