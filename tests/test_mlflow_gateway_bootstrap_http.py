"""Regression tests for HTTPError cleanup and bounded reads in mlflow-gateway-bootstrap.py."""

from __future__ import annotations

import email.message
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
import urllib.error


def _load_module():
    path = Path(__file__).resolve().parents[1] / "scripts" / "mlflow-gateway-bootstrap.py"
    spec = importlib.util.spec_from_file_location("mlflow_gateway_bootstrap", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeHTTPError(urllib.error.HTTPError):
    def __init__(self, code: int, payload: bytes) -> None:
        super().__init__("http://127.0.0.1:5000/test", code, "err", email.message.Message(), None)
        self._payload = payload
        self.closed = False

    def read(self, amt: int = -1) -> bytes:
        return self._payload if amt < 0 else self._payload[:amt]

    def close(self) -> None:
        self.closed = True


class TestMlflowGatewayBootstrapHttp(unittest.TestCase):
    def test_post_closes_http_error_and_parses_json(self) -> None:
        mod = _load_module()
        err = _FakeHTTPError(400, b'{"message":"bad"}')
        with patch.object(mod, "open_request", side_effect=err):
            code, payload = mod.post("/test", {"a": 1})
        self.assertEqual(code, 400)
        self.assertEqual(payload, {"message": "bad"})
        self.assertTrue(err.closed)

    def test_post_rejects_oversized_http_error_and_still_closes(self) -> None:
        mod = _load_module()
        err = _FakeHTTPError(500, b"x" * (mod.MAX_RESPONSE_BYTES + 10))
        with patch.object(mod, "open_request", side_effect=err):
            with self.assertRaises(ValueError):
                mod.post("/test", {"a": 1})
        self.assertTrue(err.closed)


if __name__ == "__main__":
    unittest.main()
