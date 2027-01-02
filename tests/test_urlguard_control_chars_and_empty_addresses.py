"""Tests for control-character rejection and empty resolver answers in urlguard."""

from __future__ import annotations

import unittest

from citadel.research import urlguard


def _public_resolver(_host: str, _port: int) -> tuple[str, ...]:
    return ("93.184.216.34",)


def _empty_resolver(_host: str, _port: int) -> tuple[str, ...]:
    return ()


class UrlGuardControlCharsAndEmptyAddressesTests(unittest.TestCase):
    def test_valid_public_url_passes(self) -> None:
        target = urlguard.check("https://example.com/path?a=1", resolver=_public_resolver)
        self.assertEqual(target.url, "https://example.com/path?a=1")
        self.assertEqual(target.addresses, ("93.184.216.34",))

    def test_crlf_in_url_is_refused(self) -> None:
        with self.assertRaises(urlguard.UrlRefused):
            urlguard.check("https://example.com/a\r\nX-Injected: 1", resolver=_public_resolver)

    def test_nul_and_tab_in_url_are_refused(self) -> None:
        for bad in (
            "https://example.com/a\x00b",
            "https://ex\tample.com/",
            "https://example.com/\x7f",
        ):
            with self.subTest(bad=bad), self.assertRaises(urlguard.UrlRefused):
                urlguard.check(bad, resolver=_public_resolver)

    def test_empty_resolver_result_is_refused(self) -> None:
        with self.assertRaises(urlguard.UrlRefused):
            urlguard.check("https://example.com/", resolver=_empty_resolver)


if __name__ == "__main__":
    unittest.main()
