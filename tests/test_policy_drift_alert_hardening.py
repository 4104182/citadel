"""Regression tests for HTTPException handling, bounded reads, and payload validation in scripts/policy-drift-alert.py."""

from __future__ import annotations

import http.client
import importlib.util
import pathlib
import sys
import types
import unittest
from unittest import mock

_ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load_script() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(
        "policy_drift_alert_hardening_test",
        _ROOT / "scripts" / "policy-drift-alert.py",
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


alert = _load_script()


class _FakeResponse:
    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.read_args: list[object] = []
        self.closed = False

    def read(self, amt: int | None = None) -> bytes:
        self.read_args.append(amt)
        return b""

    def close(self) -> None:
        self.closed = True


class _FakeConn:
    def __init__(self, response: _FakeResponse) -> None:
        self._response = response
        self.closed = False

    def request(self, *args: object, **kwargs: object) -> None:
        return None

    def getresponse(self) -> _FakeResponse:
        return self._response

    def close(self) -> None:
        self.closed = True


class PolicyDriftAlertHardeningTests(unittest.TestCase):
    def test_main_still_alerts_on_drift_when_push_raises_http_exception(self) -> None:
        sent: list[tuple[str, str]] = []

        def bad_push(_code: int) -> None:
            raise http.client.BadStatusLine("garbled")

        rc = alert.main(
            check=lambda: 1,
            notify=lambda prio, msg: sent.append((prio, msg)),
            push_metrics=bad_push,
        )
        self.assertEqual(rc, 1)
        self.assertEqual(len(sent), 2)
        self.assertEqual(sent[0][0], "err")
        self.assertEqual(sent[1][0], "crit")
        self.assertEqual(sent[1][1], alert.DRIFT)

    def test_push_bounds_response_read_and_closes_response(self) -> None:
        resp = _FakeResponse(status=200)
        conn = _FakeConn(resp)
        with mock.patch.object(alert.http.client, "HTTPConnection", return_value=conn):
            alert.push(0, url="http://127.0.0.1:19091")
        self.assertEqual(resp.read_args, [alert.MAX_RESPONSE_BYTES])
        self.assertTrue(resp.closed)
        self.assertTrue(conn.closed)

    def test_payload_rejects_bool_code_and_nonfinite_timestamp(self) -> None:
        with self.assertRaises(ValueError):
            alert.payload(True, 100.0)  # type: ignore[arg-type]
        for bad_now in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad_now=bad_now):
                with self.assertRaises(ValueError):
                    alert.payload(0, bad_now)


if __name__ == "__main__":
    unittest.main()
