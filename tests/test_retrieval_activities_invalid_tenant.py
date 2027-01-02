from __future__ import annotations

import sys
import types
import unittest


def _ensure_stubs() -> None:
    if "temporalio" not in sys.modules:
        temporalio = types.ModuleType("temporalio")
        activity = types.ModuleType("temporalio.activity")
        activity.defn = lambda fn: fn
        temporalio.activity = activity
        sys.modules["temporalio"] = temporalio
        sys.modules["temporalio.activity"] = activity
    if "prometheus_client" not in sys.modules:
        prom = types.ModuleType("prometheus_client")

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
        prom.__path__ = []
        sys.modules["prometheus_client"] = prom
        prom_exp = types.ModuleType("prometheus_client.exposition")
        prom_exp.CONTENT_TYPE_LATEST = "text/plain"
        prom_exp.generate_latest = lambda *a, **kw: b""
        sys.modules["prometheus_client.core"] = prom_core
        sys.modules["prometheus_client.exposition"] = prom_exp
    if "qdrant_client" not in sys.modules:
        qc = types.ModuleType("qdrant_client")
        qc.__path__ = []
        qc.QdrantClient = type("QdrantClient", (), {})
        models = types.ModuleType("qdrant_client.models")
        for name in ("Distance", "FieldCondition", "Filter", "MatchAny", "MatchValue", "PointStruct", "VectorParams"):
            setattr(models, name, type(name, (), {}))
        qc.models = models
        sys.modules["qdrant_client"] = qc
        sys.modules["qdrant_client.models"] = models
    if "citadel.telemetry" not in sys.modules:
        tel = types.ModuleType("citadel.telemetry")
        tel.record_span = lambda *a, **kw: None
        sys.modules["citadel.telemetry"] = tel
    if "psycopg" not in sys.modules:
        psycopg = types.ModuleType("psycopg")
        psycopg.connect = lambda *a, **kw: None
        sys.modules["psycopg"] = psycopg


_ensure_stubs()

from citadel.retrieval.activities import RetrievalActivities  # noqa: E402
from citadel.retrieval.types import RetrievalRequest  # noqa: E402


class _FakeAudit:
    def __init__(self) -> None:
        self.events: list[str] = []

    def append(self, **kwargs):
        self.events.append(kwargs["event_type"])
        raise AssertionError(f"audit.append should not be called: {kwargs['event_type']}")


class TestRetrievalActivitiesInvalidTenant(unittest.TestCase):
    def test_invalid_tenant_with_matching_entitlement_returns_refused(self) -> None:
        audit = _FakeAudit()
        acts = RetrievalActivities(
            audit=audit,  # type: ignore[arg-type]
            client=object(),
            embedder=object(),  # type: ignore[arg-type]
            reranker=object(),  # type: ignore[arg-type]
            analyzer_url="http://presidio:3000",
        )
        req = RetrievalRequest(
            run_id="run-1",
            tenant_id="BAD TENANT",
            user_id="user-1",
            agent_id="researcher",
            query="hello",
            entitlements=["tenant:BAD TENANT"],
        )
        outcome = acts.retrieve(req)
        self.assertEqual(outcome.status, "refused")
        self.assertEqual(outcome.rule_id, "retrieval.invalid_tenant")
        self.assertEqual(audit.events, [])


if __name__ == "__main__":
    unittest.main()
