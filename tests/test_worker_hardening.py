import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

SRC = str(Path(__file__).resolve().parent.parent / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


def _install_stubs():
    stubs = {}
    for name in (
        "temporalio",
        "temporalio.client",
        "temporalio.worker",
        "temporalio.workflow",
        "temporalio.activity",
        "temporalio.exceptions",
        "prometheus_client",
        "openfga_sdk",
        "psycopg",
        "psycopg.rows",
        "psycopg_pool",
        "opentelemetry",
        "opentelemetry.trace",
        "opentelemetry.sdk",
        "opentelemetry.sdk.resources",
        "opentelemetry.sdk.trace",
        "opentelemetry.sdk.trace.export",
        "opentelemetry.exporter",
        "opentelemetry.exporter.otlp",
        "opentelemetry.exporter.otlp.proto",
        "opentelemetry.exporter.otlp.proto.grpc",
        "opentelemetry.exporter.otlp.proto.grpc.trace_exporter",
        "citadel.audit",
        "citadel.dlp",
        "citadel.metrics",
        "citadel.telemetry",
        "citadel.policy",
        "citadel.policy.openfga",
        "citadel.runs",
        "citadel.workflows",
        "citadel.workflows.types",
    ):
        if name not in sys.modules:
            mod = types.ModuleType(name)
            stubs[name] = mod
            sys.modules[name] = mod

    sys.modules["temporalio.client"].Client = object
    sys.modules["temporalio.worker"].Worker = object
    sys.modules["citadel.audit"].AuditLedger = object
    sys.modules["citadel.policy"].RelationChecker = object
    sys.modules["citadel.policy"].RunStore = object
    sys.modules["citadel.policy.openfga"].build_checker = lambda *a, **kw: None
    sys.modules["citadel.runs"].PostgresRunStore = object
    sys.modules["citadel.metrics"].serve = lambda _port: None
    sys.modules["citadel.telemetry"].configure = lambda *a, **kw: None
    sys.modules["citadel.dlp"].trace_gate = lambda: None
    for sub in (
        "activities",
        "eval_activities",
        "evals",
        "model_step",
        "orchestrator",
        "specialist",
    ):
        setattr(sys.modules["citadel.workflows"], sub, types.SimpleNamespace())
    sys.modules["citadel.workflows.types"].WORKER_QUEUES = {
        "docker": "docker-q",
        "evals": "evals-q",
    }
    return stubs


_saved = {k: sys.modules.get(k) for k in list(sys.modules.keys())}
_stubs = _install_stubs()
try:
    from citadel import worker
finally:
    for name in _stubs:
        sys.modules.pop(name, None)


class _Ticks:
    def __init__(self, live: int) -> None:
        self.live = live
        self.calls = 0

    def wait(self, _interval: float) -> bool:
        self.calls += 1
        return self.calls > self.live


class TestWorkerHardening(unittest.TestCase):
    def test_serve_metrics_falls_back_on_out_of_range_ports(self):
        for raw in ("0", "-1", "65536", "99999"):
            ports = []
            with mock.patch.dict(os.environ, {"CITADEL_METRICS_PORT": raw}, clear=False):
                with mock.patch.object(worker.metrics, "serve", side_effect=ports.append):
                    worker._serve_metrics("docker")
            self.assertEqual(ports, [worker.DEFAULT_METRICS_PORT], msg=f"port={raw}")

    def test_beat_survives_transient_oserror_and_updates_heartbeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            hb = Path(tmp) / "heartbeat"
            orig_replace = os.replace
            calls = {"n": 0}

            def flaky_replace(src, dst):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise OSError("transient")
                return orig_replace(src, dst)

            with mock.patch.object(worker, "HEARTBEAT", hb):
                with mock.patch.object(worker.os, "replace", flaky_replace):
                    worker._beat(_Ticks(live=2))
            self.assertEqual(calls["n"], 2)
            self.assertTrue(hb.exists())
            self.assertGreater(float(hb.read_text(encoding="utf-8")), 0.0)
            self.assertEqual(list(Path(tmp).iterdir()), [hb])


if __name__ == "__main__":
    unittest.main()
