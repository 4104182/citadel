"""Unit tests for citadel.cli.http.reachable."""

from __future__ import annotations

import io
import unittest
import urllib.error
from unittest.mock import patch

from citadel.cli.http import reachable
from citadel.net import UnsafeUrl


class _FakeResponse:
    def __init__(self, status: int) -> None:
        self.status = status
        self.closed = False

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *_: object) -> None:
        self.closed = True


class _TrackingHttpError(urllib.error.HTTPError):
    def __init__(self, url: str, code: int) -> None:
        super().__init__(url, code, "err", {}, io.BytesIO(b"error"))  # type: ignore[arg-type]
        self.was_closed = False

    def close(self) -> None:
        self.was_closed = True
        super().close()


class CliHttpTest(unittest.TestCase):
    def test_rejects_non_http_scheme_before_network(self) -> None:
        with self.assertRaises(UnsafeUrl):
            reachable("file:///etc/passwd")
        with self.assertRaises(UnsafeUrl):
            reachable("ftp://example.com/health")

    def test_returns_status_and_closes_response(self) -> None:
        resp = _FakeResponse(204)
        with patch("citadel.cli.http.open_url", return_value=resp) as mock_open:
            status = reachable("http://127.0.0.1:8000/health", timeout=2.5)
        self.assertEqual(status, 204)
        self.assertTrue(resp.closed)
        self.assertEqual(mock_open.call_args.kwargs["timeout"], 2.5)

    def test_closes_http_error_stream_before_reraising(self) -> None:
        err = _TrackingHttpError("http://127.0.0.1:8000/health", 503)
        with patch("citadel.cli.http.open_url", side_effect=err):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                reachable("http://127.0.0.1:8000/health")
        self.assertEqual(ctx.exception.code, 503)
        self.assertTrue(err.was_closed)


if __name__ == "__main__":
    unittest.main()
