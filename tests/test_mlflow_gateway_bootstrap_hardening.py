"""Regression tests for HTTPError cleanup, bounded reads, and named() validation in scripts/mlflow-gateway-bootstrap.py."""

from __future__ import annotations

import email.message
import importlib.util
import io
import pathlib
import sys
import types
import unittest
import urllib.error
from unittest import mock

_ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load_script() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(
        "mlflow_gateway_bootstrap_hardening_test",
        _ROOT / "scripts" / "mlflow-gateway-bootstrap.py",
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


gw = _load_script()


class _TrackingResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body
        self.read_args: list[object] = []

    def __enter__(self) -> _TrackingResponse:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def read(self, amt: int = -1) -> bytes:
        self.read_args.append(amt)
        return self._body


class _TrackingHTTPError(urllib.error.HTTPError):
    def __init__(self, code: int, body: bytes) -> None:
        super().__init__(
            url="http://127.0.0.1:5000/api/3.0/mlflow/gateway/secrets/list",
            code=code,
            msg="err",
            hdrs=email.message.Message(),
            fp=io.BytesIO(body),
        )
        self.closed = False
        self.read_args: list[object] = []

    def read(self, amt: int | None = -1) -> bytes:
        self.read_args.append(amt)
        return self.fp.read(amt)

    def close(self) -> None:
        self.closed = True
        super().close()


class MlflowGatewayBootstrapHardeningTests(unittest.TestCase):
    def test_post_closes_http_error_and_bounds_read(self) -> None:
        err = _TrackingHTTPError(500, b'{"error": "boom"}')
        with mock.patch.object(gw, "open_request", side_effect=err):
            code, payload = gw.post("/test")
        self.assertEqual(code, 500)
        self.assertEqual(payload, {"error": "boom"})
        self.assertTrue(err.closed)
        self.assertEqual(err.read_args, [gw.MAX_RESPONSE_BYTES])

    def test_open_request_bounds_read_and_rejects_oversized(self) -> None:
        resp = _TrackingResponse(b"x" * (gw.MAX_RESPONSE_BYTES + 1))
        with mock.patch.object(gw.urllib.request, "urlopen", return_value=resp):
            with self.assertRaises(ValueError):
                gw.open_request(gw.urllib.request.Request("http://127.0.0.1:5000/test"))
        self.assertEqual(resp.read_args, [gw.MAX_RESPONSE_BYTES + 1])

    def test_named_handles_malformed_payload_and_skips_incomplete_items(self) -> None:
        self.assertEqual(gw.named([], "secrets"), {})  # type: ignore[arg-type]
        self.assertEqual(
            gw.named(
                {
                    "secrets": [
                        "bad",
                        {"name": None, "secret_id": "s-0"},
                        {"secret_name": "omniroute", "secret_id": "s-1"},
                    ]
                },
                "secrets",
            ),
            {"omniroute": "s-1"},
        )


if __name__ == "__main__":
    unittest.main()
