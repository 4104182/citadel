"""Regression tests for explicit port 0 in research.urlguard.check()."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "research" / "urlguard.py"
_SPEC = importlib.util.spec_from_file_location("citadel_urlguard_test_port0", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

check = _MOD.check
UrlRefused = _MOD.UrlRefused


def _public_resolver(host: str, port: int) -> tuple[str, ...]:
    return ("93.184.216.34",)


class TestUrlguardPortZero(unittest.TestCase):
    def test_http_port_zero_is_refused(self) -> None:
        with self.assertRaises(UrlRefused):
            check("http://example.com:0/", resolver=_public_resolver)

    def test_https_port_zero_is_refused(self) -> None:
        with self.assertRaises(UrlRefused):
            check("https://example.com:0/", resolver=_public_resolver)

    def test_default_ports_are_still_allowed(self) -> None:
        http_target = check("http://example.com/", resolver=_public_resolver)
        https_target = check("https://example.com/", resolver=_public_resolver)
        self.assertEqual(http_target.port, 80)
        self.assertEqual(https_target.port, 443)


if __name__ == "__main__":
    unittest.main()
