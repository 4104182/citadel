from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from urllib.request import Request


def _load_net():
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "net.py"
    spec = importlib.util.spec_from_file_location("_citadel_net_netloc_test_mod", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestNetOpenUrlNetloc(unittest.TestCase):
    def test_refuses_http_url_without_host(self) -> None:
        mod = _load_net()
        called: list[str] = []

        def fake_opener(req: Request, *, timeout: float) -> object:
            called.append(req.full_url)
            return object()

        for bad in ("http://", "https://", "http:/only/path", "https:///path"):
            with self.subTest(bad=bad):
                req = Request(bad)
                with self.assertRaises(mod.UnsafeUrl):
                    mod.open_url(req, timeout=5, opener=fake_opener)
        self.assertEqual(called, [])

    def test_allows_valid_http_and_https_urls(self) -> None:
        mod = _load_net()
        seen: list[str] = []

        def fake_opener(req: Request, *, timeout: float) -> object:
            seen.append(req.full_url)
            return object()

        for good in ("http://example.com/a", "https://example.com:8443/b"):
            with self.subTest(good=good):
                mod.open_url(Request(good), timeout=5, opener=fake_opener)
        self.assertEqual(seen, ["http://example.com/a", "https://example.com:8443/b"])


if __name__ == "__main__":
    unittest.main()
