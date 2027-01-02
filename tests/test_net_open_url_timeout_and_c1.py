"""Regression tests for timeout and C1 control char validation in citadel.net.open_url."""

from __future__ import annotations

import pathlib
import sys
import unittest
from urllib.request import Request

_SRC_ROOT = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))

from citadel.net import UnsafeUrl, open_url


class TestNetOpenUrlTimeoutAndC1(unittest.TestCase):
    def test_valid_url_and_timeout_call_opener(self) -> None:
        seen: list[tuple[str, float]] = []

        def fake_opener(req: Request, *, timeout: float) -> str:
            seen.append((req.full_url, timeout))
            return "ok"

        result = open_url(Request("https://example.com/path"), timeout=5.0, opener=fake_opener)
        self.assertEqual(result, "ok")
        self.assertEqual(seen, [("https://example.com/path", 5.0)])

    def test_rejects_c1_control_characters_in_url(self) -> None:
        def boom(_req: Request, *, timeout: float) -> None:
            raise AssertionError("opener must not be called")

        for ch in ("\x80", "\x85", "\x9b", "\x9f"):
            with self.subTest(char=repr(ch)):
                with self.assertRaises(UnsafeUrl):
                    open_url(Request(f"https://example.com/{ch}path"), timeout=5.0, opener=boom)

    def test_rejects_invalid_timeout(self) -> None:
        def boom(_req: Request, *, timeout: float) -> None:
            raise AssertionError("opener must not be called")

        for bad in (0, -1.0, float("nan"), float("inf"), float("-inf"), True, False, None, "5"):
            with self.subTest(timeout=bad):
                with self.assertRaises(ValueError):
                    open_url(
                        Request("https://example.com/path"),
                        timeout=bad,  # type: ignore[arg-type]
                        opener=boom,
                    )


if __name__ == "__main__":
    unittest.main()
