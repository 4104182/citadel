"""Regression tests for HTTPError cleanup, decode safety, and admin_token validation in scripts/bootstrap-identity.py."""

from __future__ import annotations

import email.message
import importlib.util
import io
import os
import pathlib
import sys
import types
import unittest
import urllib.error
from unittest import mock

_ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load_script() -> types.ModuleType:
    saved = {name: sys.modules.get(name) for name in ("citadel", "citadel.net")}
    try:
        pkg = types.ModuleType("citadel")
        pkg.__path__ = []
        sys.modules["citadel"] = pkg

        net_stub = types.ModuleType("citadel.net")
        net_stub.open_url = lambda req, timeout=20: None
        sys.modules["citadel.net"] = net_stub

        spec = importlib.util.spec_from_file_location(
            "bootstrap_identity_hardening_test",
            _ROOT / "scripts" / "bootstrap-identity.py",
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for name, previous in saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous


boot = _load_script()


class _TrackingHTTPError(urllib.error.HTTPError):
    def __init__(self, code: int, body: bytes) -> None:
        super().__init__(
            url="http://127.0.0.1:18081/admin",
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


class BootstrapIdentityHardeningTests(unittest.TestCase):
    def test_call_closes_http_error_bounds_read_and_replaces_bad_utf8(self) -> None:
        err = _TrackingHTTPError(500, b"\xff\xfe" + b"x" * 1000)
        with mock.patch.object(boot, "open_url", side_effect=err):
            out = boot.call("http://127.0.0.1:18081/admin", None, {})
        self.assertTrue(err.closed)
        self.assertEqual(out["_http"], 500)
        self.assertLessEqual(len(out["_body"]), 300)

    def test_admin_token_exits_cleanly_when_env_missing_or_response_malformed(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(SystemExit):
                boot.admin_token()

        with mock.patch.dict(
            os.environ,
            {"KEYCLOAK_ADMIN_USER": "admin", "KEYCLOAK_ADMIN_PASSWORD": "pw"},
            clear=True,
        ):
            for bad_out in ([], {"access_token": ""}, {"access_token": 123}):
                with self.subTest(bad_out=bad_out):
                    with mock.patch.object(boot, "call", return_value=bad_out):
                        with self.assertRaises(SystemExit):
                            boot.admin_token()


if __name__ == "__main__":
    unittest.main()
