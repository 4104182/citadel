"""Regression tests for HTTPError cleanup and bounded reads in citadel.dlp._analyze."""

from __future__ import annotations

import email.message
import importlib.util
import io
import json
from pathlib import Path
import sys
import types
import unittest
from unittest import mock
import urllib.error

REPO = Path(__file__).resolve().parents[1]
SRC = str(REPO / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


def _load_dlp():
    stub_metrics = types.ModuleType("citadel.metrics")
    stub_metrics.dlp_decisions = mock.MagicMock()
    stub_metrics.dlp_duration = mock.MagicMock()
    with mock.patch.dict(sys.modules, {"citadel.metrics": stub_metrics}):
        spec = importlib.util.spec_from_file_location("citadel_dlp_under_test", REPO / "src/citadel/dlp.py")
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel_dlp_under_test"] = mod
        spec.loader.exec_module(mod)
        return mod


class _TrackingResponse(io.BytesIO):
    def __init__(self, payload: bytes) -> None:
        super().__init__(payload)
        self.read_sizes: list[int | None] = []
        self.closed_flag = False

    def read(self, size: int | None = -1) -> bytes:
        self.read_sizes.append(size)
        return super().read(size)

    def __enter__(self) -> _TrackingResponse:
        return self

    def __exit__(self, *_args: object) -> bool:
        self.close()
        return False

    def close(self) -> None:
        self.closed_flag = True
        super().close()


class _TrackingHTTPError(urllib.error.HTTPError):
    def __init__(self, url: str, code: int) -> None:
        super().__init__(url, code, "err", email.message.Message(), io.BytesIO(b"error"))
        self.closed_flag = False

    def close(self) -> None:
        self.closed_flag = True
        super().close()


class DlpHttpHardeningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dlp = _load_dlp()

    def test_analyze_closes_http_error_stream(self) -> None:
        err = _TrackingHTTPError("http://dlp:5000/analyze", 503)

        def opener(_req: object, timeout: float = 0) -> object:
            raise err

        with self.assertRaises(self.dlp.DlpUnavailable):
            self.dlp._analyze("hello", "http://dlp:5000", opener)
        self.assertTrue(err.closed_flag)

    def test_analyze_rejects_oversized_response_and_reads_bounded(self) -> None:
        resp = _TrackingResponse(b"[" + b" " * (self.dlp.MAX_RESPONSE_BYTES + 1) + b"]")

        def opener(_req: object, timeout: float = 0) -> _TrackingResponse:
            return resp

        with self.assertRaises(self.dlp.DlpUnavailable):
            self.dlp._analyze("hello", "http://dlp:5000", opener)
        self.assertTrue(resp.closed_flag)
        self.assertEqual(resp.read_sizes, [self.dlp.MAX_RESPONSE_BYTES + 1])

    def test_analyze_accepts_valid_payload_within_limit(self) -> None:
        body = json.dumps([]).encode()
        resp = _TrackingResponse(body)

        def opener(_req: object, timeout: float = 0) -> _TrackingResponse:
            return resp

        out = self.dlp._analyze("hello", "http://dlp:5000", opener)
        self.assertEqual(out, [])
        self.assertTrue(resp.closed_flag)
        self.assertEqual(resp.read_sizes, [self.dlp.MAX_RESPONSE_BYTES + 1])


if __name__ == "__main__":
    unittest.main()
