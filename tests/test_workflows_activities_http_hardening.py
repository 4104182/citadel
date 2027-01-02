import io
import sys
import types
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

SRC = str(Path(__file__).resolve().parent.parent / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


def _install_stubs():
    stubs = {}
    for name in (
        "temporalio",
        "temporalio.activity",
        "temporalio.exceptions",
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
        "prometheus_client",
        "citadel.metrics",
        "citadel.telemetry",
    ):
        if name not in sys.modules:
            mod = types.ModuleType(name)
            stubs[name] = mod
            sys.modules[name] = mod

    ta = sys.modules["temporalio.activity"]
    ta.defn = lambda fn=None, **_kw: fn if fn is not None else (lambda f: f)
    ta.logger = types.SimpleNamespace(info=lambda *a, **kw: None, warning=lambda *a, **kw: None)
    sys.modules["temporalio.exceptions"].ApplicationError = type(
        "ApplicationError", (Exception,), {}
    )
    sys.modules["citadel.metrics"] = types.SimpleNamespace(record_dlp=lambda *a, **kw: None, record_tool=lambda *a, **kw: None)
    sys.modules["citadel.telemetry"].record_root_span = lambda *a, **kw: types.SimpleNamespace(
        __enter__=lambda s: s, __exit__=lambda *a: False
    )
    sys.modules["citadel.telemetry"].record_span = sys.modules["citadel.telemetry"].record_root_span

    return stubs


_stubs = _install_stubs()
try:
    from citadel.workflows import activities
finally:
    for name in _stubs:
        sys.modules.pop(name, None)


class _TrackingHTTPError(urllib.error.HTTPError):
    def __init__(self, code: int, body: bytes):
        super().__init__("http://example.test/op", code, "err", {}, io.BytesIO(body))
        self.closed = False
        self.read_sizes = []

    def read(self, amt=-1):
        self.read_sizes.append(amt)
        return self.fp.read(amt)

    def close(self):
        self.closed = True
        super().close()


class _FakeResponse:
    def __init__(self, body: bytes):
        self._buf = io.BytesIO(body)
        self.read_sizes = []

    def read(self, amt=-1):
        self.read_sizes.append(amt)
        return self._buf.read(amt)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeCall:
    tool = "inspect_containers"
    run_id = "run-1"
    step = 1
    tenant_id = "t1"
    user_id = "u1"
    agent = "docker"
    arguments = {}


class TestWorkflowsActivitiesHttpHardening(unittest.TestCase):
    def _make_impl(self):
        return activities.ToolActivities(
            checker=None,
            run_store=None,
            dsn="postgresql:///x",
            runner_url="http://tool-runner:8020",
            operator_url="http://operator:8030",
            audit=types.SimpleNamespace(record=lambda *a, **kw: None),
        )

    def test_refusal_reason_closes_error_and_reads_bounded(self):
        err = _TrackingHTTPError(403, b'{"detail":{"reason":"policy denied"}}')
        reason = activities._refusal_reason(err)
        self.assertEqual(reason, "policy denied")
        self.assertTrue(err.closed)
        self.assertGreater(err.read_sizes[0], 0)

    def test_post_closes_http_error_and_reads_bounded(self):
        impl = self._make_impl()
        err = _TrackingHTTPError(403, b"forbidden")
        with mock.patch.object(activities, "open_url", side_effect=err):
            result = impl._post("http://tool-runner:8020/run", b"{}", _FakeCall())
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.rule_id, "tool.refused")
        self.assertTrue(err.closed)
        self.assertGreater(err.read_sizes[0], 0)

    def test_post_rejects_non_dict_json_response(self):
        impl = self._make_impl()
        resp = _FakeResponse(b'["not", "a", "dict"]')
        with mock.patch.object(activities, "open_url", return_value=resp):
            result = impl._post("http://tool-runner:8020/run", b"{}", _FakeCall())
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.rule_id, "tool.error")
        self.assertGreater(resp.read_sizes[0], 0)

    def test_post_rejects_oversized_response(self):
        impl = self._make_impl()
        oversized = b'{"ok":"' + (b"a" * (1024 * 1024 + 16)) + b'"}'
        resp = _FakeResponse(oversized)
        with mock.patch.object(activities, "open_url", return_value=resp):
            result = impl._post("http://tool-runner:8020/run", b"{}", _FakeCall())
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.rule_id, "tool.error")


if __name__ == "__main__":
    unittest.main()
