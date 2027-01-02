"""Regression tests for close_request in citadel.approval_requests."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock


def _ensure_stub(name: str, attrs: dict[str, object] | None = None) -> None:
    if name in sys.modules:
        return
    try:
        if importlib.util.find_spec(name) is not None:
            return
    except (ImportError, ValueError):
        pass
    mod = types.ModuleType(name)
    for key, val in (attrs or {}).items():
        setattr(mod, key, val)
    sys.modules[name] = mod


def _load_approval_requests():
    class _NoopMetric:
        def __init__(self, *a, **kw):
            pass

        def labels(self, *a, **kw):
            return self

        def inc(self, *a, **kw):
            pass

        def observe(self, *a, **kw):
            pass

    _ensure_stub(
        "prometheus_client",
        {
            "Counter": _NoopMetric,
            "Histogram": _NoopMetric,
            "generate_latest": lambda *a, **kw: b"",
        },
    )
    _ensure_stub("prometheus_client.core", {"CollectorRegistry": _NoopMetric})
    _ensure_stub("prometheus_client.exposition", {"CONTENT_TYPE_LATEST": "text/plain"})
    _ensure_stub("psycopg", {"Connection": object, "connect": lambda *a, **kw: None})

    path = Path(__file__).resolve().parents[1] / "src" / "citadel" / "approval_requests.py"
    spec = importlib.util.spec_from_file_location("citadel_approval_requests_close_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeConn:
    def __init__(self, row):
        self._row = row
        self.executed: list[tuple[str, tuple]] = []

    def execute(self, sql, params):
        self.executed.append((sql, params))
        return types.SimpleNamespace(fetchone=lambda: self._row)


class TestApprovalRequestsClose(unittest.TestCase):
    def test_rejects_non_bool_approved_before_db_write(self) -> None:
        mod = _load_approval_requests()
        for bad in ("false", "true", 1, 0, None):
            with self.subTest(bad=bad):
                with mock.patch.object(mod, "tenant_connection") as mock_tc:
                    with self.assertRaises(ValueError):
                        mod.close_request(
                            dsn="postgres://test",
                            tenant_id="lab-a",
                            request_id="abcdef01-2345-6789-abcd-ef0123456789",
                            approved=bad,
                            approver="alice",
                            reason="ok",
                        )
                    mock_tc.assert_not_called()

    def test_skips_metric_when_elapsed_is_none(self) -> None:
        mod = _load_approval_requests()
        conn = _FakeConn((None,))

        @contextmanager
        def _fake_tc(_dsn, _tenant):
            yield conn

        with (
            mock.patch.object(mod, "tenant_connection", _fake_tc),
            mock.patch.object(mod.metrics, "approval_decision") as mock_metric,
        ):
            mod.close_request(
                dsn="postgres://test",
                tenant_id="lab-a",
                request_id="abcdef01-2345-6789-abcd-ef0123456789",
                approved=False,
                approver="alice",
                reason="no",
            )
        mock_metric.assert_not_called()
        self.assertEqual(conn.executed[0][1][0], "denied")

    def test_records_metric_when_elapsed_present(self) -> None:
        mod = _load_approval_requests()
        conn = _FakeConn((12.5,))

        @contextmanager
        def _fake_tc(_dsn, _tenant):
            yield conn

        with (
            mock.patch.object(mod, "tenant_connection", _fake_tc),
            mock.patch.object(mod.metrics, "approval_decision") as mock_metric,
        ):
            mod.close_request(
                dsn="postgres://test",
                tenant_id="lab-a",
                request_id="abcdef01-2345-6789-abcd-ef0123456789",
                approved=True,
                approver="alice",
                reason="yes",
            )
        mock_metric.assert_called_once_with("approved", 12.5)


if __name__ == "__main__":
    unittest.main()
