from __future__ import annotations

import pathlib
import sys
import unittest
from urllib.request import Request

_SRC_ROOT = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))

from citadel.net import UnsafeUrl, open_url


class TestOpenUrlValidation(unittest.TestCase):
    def test_rejects_missing_hostname(self) -> None:
        req = Request("http:///path")
        with self.assertRaises(UnsafeUrl):
            open_url(req, timeout=5.0, opener=lambda r, timeout: "ok")

    def test_rejects_control_characters_in_url(self) -> None:
        for url in ("http://example.com/\r\nx", "http://example.com/\nx", "http://example.com/\x00"):
            with self.subTest(url=url):
                req = Request(url)
                with self.assertRaises(UnsafeUrl):
                    open_url(req, timeout=5.0, opener=lambda r, timeout: "ok")

    def test_rejects_invalid_timeout(self) -> None:
        req = Request("https://example.com/api")
        for bad in (0, -1.0, float("nan"), float("inf"), float("-inf"), True, False):
            with self.subTest(timeout=bad):
                with self.assertRaises(ValueError):
                    open_url(req, timeout=bad, opener=lambda r, timeout: "ok")  # type: ignore[arg-type]

    def test_allows_valid_http_and_https_url(self) -> None:
        req = Request("https://example.com/api")
        self.assertEqual(open_url(req, timeout=5.0, opener=lambda r, timeout: "ok"), "ok")


if __name__ == "__main__":
    unittest.main()
