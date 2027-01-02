from __future__ import annotations

import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import patch


def _ensure_stubs() -> None:
    if "fastapi" not in sys.modules:
        fa = types.ModuleType("fastapi")
        fa.Depends = lambda fn=None: fn
        fa.FastAPI = type("FastAPI", (), {"__init__": lambda self, *a, **kw: None})
        fa.HTTPException = type("HTTPException", (Exception,), {})
        fa.Header = lambda default=None, **kw: default
        fa.Query = lambda default=None, **kw: default
        fa.Request = type("Request", (), {})
        fa.Response = type("Response", (), {})
        fa.status = SimpleNamespace(
            HTTP_401_UNAUTHORIZED=401,
            HTTP_403_FORBIDDEN=403,
            HTTP_503_SERVICE_UNAVAILABLE=503,
        )
        fa_resp = types.ModuleType("fastapi.responses")
        fa_resp.PlainTextResponse = type("PlainTextResponse", (), {})
        fa.__path__ = []
        sys.modules["fastapi"] = fa
        sys.modules["fastapi.responses"] = fa_resp

    if "pydantic" not in sys.modules:
        pd = types.ModuleType("pydantic")

        class _BaseModel:
            pass

        pd.BaseModel = _BaseModel
        pd.ConfigDict = lambda **kw: kw
        pd.Field = lambda *a, **kw: None
        pd.AfterValidator = lambda fn: fn
        pd.model_validator = lambda *a, **kw: (lambda fn: fn)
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

    if "temporalio" not in sys.modules:
        temp = types.ModuleType("temporalio")
        temp.__path__ = []
        temp_client = types.ModuleType("temporalio.client")
        temp_client.Client = type("Client", (), {})
        sys.modules["temporalio"] = temp
        sys.modules["temporalio.client"] = temp_client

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

    if "starlette" not in sys.modules:
        st = types.ModuleType("starlette")
        st.__path__ = []
        st_conc = types.ModuleType("starlette.concurrency")
        st_conc.run_in_threadpool = lambda fn, *a, **kw: fn(*a, **kw)
        sys.modules["starlette"] = st
        sys.modules["starlette.concurrency"] = st_conc

    if "citadel.policy.openfga" not in sys.modules:
        ofga = types.ModuleType("citadel.policy.openfga")
        ofga.build_checker = lambda *a, **kw: None
        sys.modules["citadel.policy.openfga"] = ofga

    if "citadel.telemetry" not in sys.modules:
        tel = types.ModuleType("citadel.telemetry")
        tel.record_span = lambda *a, **kw: None
        sys.modules["citadel.telemetry"] = tel


_ensure_stubs()

from citadel.api import app as api_app  # noqa: E402
from citadel.identity import IdentityError  # noqa: E402


class TestVerifierFromEnv(unittest.TestCase):
    def test_rejects_blank_or_whitespace_issuer(self) -> None:
        for bad_issuer in ("", "   "):
            with self.subTest(issuer=bad_issuer):
                with patch.dict(os.environ, {"KEYCLOAK_ISSUER": bad_issuer}, clear=True):
                    with self.assertRaises(IdentityError):
                        api_app._verifier_from_env()

    def test_falls_back_when_audience_or_jwks_url_blank(self) -> None:
        captured: dict[str, object] = {}

        class _FakeJWKClient:
            def __init__(self, url: str, cache_keys: bool = False) -> None:
                captured["jwks_url"] = url
                captured["cache_keys"] = cache_keys

        with (
            patch.dict(
                os.environ,
                {
                    "KEYCLOAK_ISSUER": " https://idp.example/realms/citadel ",
                    "KEYCLOAK_AUDIENCE": "   ",
                    "KEYCLOAK_JWKS_URL": "",
                },
                clear=True,
            ),
            patch.object(api_app.jwt, "PyJWKClient", _FakeJWKClient),
        ):
            verifier = api_app._verifier_from_env()

        self.assertEqual(verifier._issuer, "https://idp.example/realms/citadel")
        self.assertEqual(verifier._audience, "citadel-agent")
        self.assertEqual(
            captured["jwks_url"],
            "https://idp.example/realms/citadel/protocol/openid-connect/certs",
        )


if __name__ == "__main__":
    unittest.main()
