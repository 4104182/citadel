"""Regression tests for empty userinfo (@ / :@) in research.urlguard.check()."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "research" / "urlguard.py"
_SPEC = importlib.util.spec_from_file_location("citadel_urlguard_test_userinfo", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

check = _MOD.check
UrlRefused = _MOD.UrlRefused


def _public_resolver(host: str, port: int) -> tuple[str, ...]:
    return ("93.184.216.34",)


class TestUrlguardEmptyUserinfo(unittest.TestCase):
    def test_empty_username_at_sign_is_refused(self) -> None:
        with self.assertRaises(UrlRefused):
            check("http://@example.com/", resolver=_public_resolver)

    def test_empty_username_and_password_is_refused(self) -> None:
        with self.assertRaises(UrlRefused):
            check("https://:@example.com/", resolver=_public_resolver)

    def test_normal_url_without_userinfo_is_allowed(self) -> None:
        target = check("https://example.com/path?a=b", resolver=_public_resolver)
        self.assertEqual(target.host, "example.com")
        self.assertEqual(target.port, 443)


if __name__ == "__main__":
    unittest.main()
