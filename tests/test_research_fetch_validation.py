from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "research" / "fetch.py"


def _load_fetch():
    @dataclass(frozen=True)
    class Target:
        scheme: str
        host: str
        port: int
        path: str
        addresses: tuple[str, ...]

    class UrlRefused(ValueError):
        pass

    citadel_pkg = types.ModuleType("citadel")
    research_pkg = types.ModuleType("citadel.research")
    urlguard_mod = types.ModuleType("citadel.research.urlguard")
    urlguard_mod.Resolver = object
    urlguard_mod.Target = Target
    urlguard_mod.UrlRefused = UrlRefused
    urlguard_mod.check = lambda url, resolver=None: Target(
        scheme="https", host="example.com", port=443, path="/", addresses=("93.184.216.34",)
    )

    names = ("citadel", "citadel.research", "citadel.research.urlguard")
    prev = {k: sys.modules.get(k) for k in names}
    sys.modules["citadel"] = citadel_pkg
    sys.modules["citadel.research"] = research_pkg
    sys.modules["citadel.research.urlguard"] = urlguard_mod
    try:
        spec = importlib.util.spec_from_file_location("citadel.research.fetch", MODULE_PATH)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel.research.fetch"] = mod
        spec.loader.exec_module(mod)
        return mod, Target
    finally:
        for k, v in prev.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


fetch_mod, Target = _load_fetch()


class _FakeResponse:
    def __init__(self, status: int, headers: dict[str, str], body: bytes = b"") -> None:
        self.status = status
        self._headers = headers
        self._body = body
        self.closed = False

    def getheader(self, name: str, default=None):
        return self._headers.get(name, default)

    def read(self, n: int = -1) -> bytes:
        return self._body if n < 0 else self._body[:n]

    def close(self) -> None:
        self.closed = True


class _FakeConn:
    def __init__(self, response: _FakeResponse) -> None:
        self._response = response
        self.closed = False

    def request(self, method: str, path: str, headers: dict[str, str]) -> None:
        pass

    def getresponse(self) -> _FakeResponse:
        return self._response

    def close(self) -> None:
        self.closed = True


class ResearchFetchValidationTests(unittest.TestCase):
    def test_hop_rejects_control_chars_in_redirect_location(self) -> None:
        target = Target("https", "example.com", 443, "/", ("93.184.216.34",))
        for bad_loc in ("https://example.com/a\r\nX: 1", "https://example.com/a\nb", "https://example.com/\x00"):
            with self.subTest(bad_loc=bad_loc):
                conn = _FakeConn(_FakeResponse(302, {"Location": bad_loc}))
                with self.assertRaises(fetch_mod.FetchFailed):
                    fetch_mod._hop(target, conn, 1024)

    def test_hop_strips_redirect_location_and_closes_response(self) -> None:
        target = Target("https", "example.com", 443, "/", ("93.184.216.34",))
        resp = _FakeResponse(302, {"Location": "  https://example.com/next  "})
        conn = _FakeConn(resp)
        loc, _, _, _ = fetch_mod._hop(target, conn, 1024)
        self.assertEqual(loc, "https://example.com/next")
        self.assertTrue(resp.closed)

    def test_open_rejects_empty_addresses_clearly(self) -> None:
        target = Target("https", "example.com", 443, "/", ())
        with self.assertRaises(fetch_mod.FetchFailed) as ctx:
            fetch_mod._open(target, timeout=5.0, max_bytes=1024, connect=lambda *a: None)
        self.assertNotIn("None", str(ctx.exception))

    def test_extract_rejects_non_bytes_or_non_string_content_type(self) -> None:
        with self.assertRaises(TypeError):
            fetch_mod.extract("not-bytes", "text/plain")  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            fetch_mod.extract(b"ok", None)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
