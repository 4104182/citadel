"""Regression tests for HTTPError cleanup, bounded reads, agent validation, and status_of in scripts/start-run.py."""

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
        "start_run_hardening_test",
        _ROOT / "scripts" / "start-run.py",
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


sr = _load_script()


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
    def __init__(self, code: int) -> None:
        super().__init__(
            url="http://127.0.0.1:18000/runs",
            code=code,
            msg="err",
            hdrs=email.message.Message(),
            fp=io.BytesIO(b""),
        )
        self.closed = False

    def close(self) -> None:
        self.closed = True
        super().close()


class StartRunHardeningTests(unittest.TestCase):
    def test_poll_status_closes_401_http_error(self) -> None:
        err = _TrackingHTTPError(401)
        with (
            mock.patch.object(sr, "status_of", side_effect=[err, "completed"]),
            mock.patch.object(sr, "user_token", return_value="fresh-tok"),
        ):
            status, token = sr.poll_status("old-tok", "run-1", "alice")
        self.assertEqual((status, token), ("completed", "fresh-tok"))
        self.assertTrue(err.closed)

    def test_open_request_bounds_read_and_rejects_oversized(self) -> None:
        resp = _TrackingResponse(b"x" * (sr.MAX_RESPONSE_BYTES + 1))
        with mock.patch.object(sr.urllib.request, "urlopen", return_value=resp):
            with self.assertRaises(ValueError):
                sr.open_request(sr.urllib.request.Request("http://127.0.0.1:18000/runs"))
        self.assertEqual(resp.read_args, [sr.MAX_RESPONSE_BYTES + 1])

    def test_default_pack_rejects_traversal_agent_names(self) -> None:
        for bad_agent in ("", "../etc", "a/b", "docker\\x", "-flag", "agent with space"):
            with self.subTest(bad_agent=bad_agent):
                with self.assertRaises(SystemExit):
                    sr.default_pack(bad_agent)

    def test_status_of_handles_malformed_listing(self) -> None:
        for bad_listing in ([], {"runs": None}, {"runs": ["bad", {"id": "run-1"}]}):
            with self.subTest(bad_listing=bad_listing):
                with mock.patch.object(sr, "open_request", return_value=bad_listing):
                    self.assertIsNone(sr.status_of("tok", "run-1"))


if __name__ == "__main__":
    unittest.main()
