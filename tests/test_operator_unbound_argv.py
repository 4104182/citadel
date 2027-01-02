from __future__ import annotations

import sys
import types
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch


def _ensure_stubs() -> None:
    if "fastapi" not in sys.modules:
        fa = types.ModuleType("fastapi")

        class HTTPException(Exception):
            def __init__(self, status_code: int, detail=None):
                super().__init__(str(detail))
                self.status_code = status_code
                self.detail = detail

        class FastAPI:
            def __init__(self, *a, **kw):
                pass

            def get(self, *a, **kw):
                return lambda fn: fn

            def post(self, *a, **kw):
                return lambda fn: fn

        fa.Depends = lambda fn=None: fn
        fa.FastAPI = FastAPI
        fa.HTTPException = HTTPException
        fa.Header = lambda default=None, **kw: default
        fa.status = SimpleNamespace(HTTP_401_UNAUTHORIZED=401, HTTP_403_FORBIDDEN=403)
        sys.modules["fastapi"] = fa

    if "pydantic" not in sys.modules:
        pd = types.ModuleType("pydantic")

        class BaseModel:
            pass

        pd.BaseModel = BaseModel
        pd.ConfigDict = lambda **kw: kw
        pd.Field = lambda *a, **kw: None
        pd.AfterValidator = lambda fn: fn
        sys.modules["pydantic"] = pd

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

    if "citadel.telemetry" not in sys.modules:
        tel = types.ModuleType("citadel.telemetry")
        tel.record_span = lambda *a, **kw: None
        sys.modules["citadel.telemetry"] = tel


_ensure_stubs()

from citadel.operator import app as operator_app  # noqa: E402


class TestOperatorUnboundArgvOnFileNotFound(unittest.TestCase):
    def test_file_not_found_before_argv_assignment_returns_503(self) -> None:
        req = SimpleNamespace(
            run_id="run-1",
            tool="open_remediation_pr",
            arguments={"body": "hi"},
            approval_ref="apr-1",
        )
        ctx = SimpleNamespace(tenant_id="tenant-a", run_id="run-1", user_id="u1", agent_id="github")
        claims = SimpleNamespace(
            ref="apr-1",
            tenant_id="tenant-a",
            run_id="run-1",
            tool="open_remediation_pr",
            approver="alice",
        )
        with (
            patch.object(operator_app, "bind_identity", lambda *a, **kw: None),
            patch.object(operator_app, "_dsn", lambda: "postgres://unused"),
            patch.object(operator_app, "resolve_approval", lambda **kw: claims),
            patch.object(operator_app, "_already_used", lambda *a, **kw: False),
            patch.object(operator_app, "_guard", lambda text, **kw: (text, {"action": "pass"})),
            patch.object(operator_app, "_body_file", lambda *a, **kw: nullcontext(None)),
            patch.object(operator_app, "build_argv", side_effect=FileNotFoundError("missing")),
        ):
            with self.assertRaises(operator_app.HTTPException) as raised:
                operator_app.execute(req, ctx)
        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("open_remediation_pr", str(raised.exception.detail))


if __name__ == "__main__":
    unittest.main()
