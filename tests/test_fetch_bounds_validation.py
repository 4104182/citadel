"""Regression tests validating timeout and max_bytes in citadel.research.fetch."""

from __future__ import annotations

import importlib.util
import math
import sys
import types
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_FETCH_PATH = _REPO_ROOT / "src" / "citadel" / "research" / "fetch.py"


def _load_fetch():
    urlguard_stub = types.ModuleType("citadel.research.urlguard")
    urlguard_stub.Resolver = object
    urlguard_stub.Target = types.SimpleNamespace
    urlguard_stub.UrlRefused = type("UrlRefused", (Exception,), {})
    urlguard_stub.check = lambda url, resolver=None: types.SimpleNamespace(
        scheme="https", host="example.com", addresses=("93.184.216.34",), port=443, path="/"
    )
    sys.modules.setdefault("citadel", types.ModuleType("citadel"))
    sys.modules.setdefault("citadel.research", types.ModuleType("citadel.research"))
    sys.modules["citadel.research.urlguard"] = urlguard_stub

    spec = importlib.util.spec_from_file_location("citadel_research_fetch_under_test", _FETCH_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


fetch_mod = _load_fetch()


class _FakeResponse:
    status = 200

    def getheader(self, name: str) -> str | None:
        return "text/plain" if name.lower() == "content-type" else None

    def read(self, n: int = -1) -> bytes:
        # Negative n in http.client means read until EOF (unbounded).
        return b"x" * 100 if n < 0 else b"x" * min(n, 100)


class _FakeConn:
    def request(self, method: str, path: str, headers: dict) -> None:
        pass

    def getresponse(self) -> _FakeResponse:
        return _FakeResponse()

    def close(self) -> None:
        pass


class TestFetchBoundsValidation(unittest.TestCase):
    def test_rejects_invalid_max_bytes(self) -> None:
        for bad in (True, False, 0, -1, -2, 1.5):
            with self.subTest(max_bytes=bad):
                with self.assertRaises(ValueError):
                    fetch_mod.fetch(
                        "https://example.com/",
                        max_bytes=bad,
                        connect=lambda *a: _FakeConn(),
                    )

    def test_rejects_invalid_timeout(self) -> None:
        for bad in (True, False, 0, -1.0, math.nan, math.inf, -math.inf):
            with self.subTest(timeout=bad):
                with self.assertRaises(ValueError):
                    fetch_mod.fetch(
                        "https://example.com/",
                        timeout=bad,
                        connect=lambda *a: _FakeConn(),
                    )

    def test_accepts_valid_timeout_and_max_bytes(self) -> None:
        page = fetch_mod.fetch(
            "https://example.com/",
            timeout=5.0,
            max_bytes=10,
            connect=lambda *a: _FakeConn(),
        )
        self.assertEqual(page.body, b"x" * 10)
        self.assertTrue(page.truncated)


if __name__ == "__main__":
    unittest.main()
