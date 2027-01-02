from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "research" / "client.py"


def _load_client():
    citadel_pkg = types.ModuleType("citadel")
    net_mod = types.ModuleType("citadel.net")
    net_mod.open_url = lambda req, timeout=None, opener=None: None
    prev = {k: sys.modules.get(k) for k in ("citadel", "citadel.net")}
    sys.modules["citadel"] = citadel_pkg
    sys.modules["citadel.net"] = net_mod
    try:
        spec = importlib.util.spec_from_file_location("citadel.research.client", MODULE_PATH)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel.research.client"] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, v in prev.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


client = _load_client()


class ResearchClientValidationTests(unittest.TestCase):
    def test_search_web_rejects_empty_query_or_base_url(self) -> None:
        for q, base in [("", "http://searx:8080"), ("   ", "http://searx:8080"), (None, "http://searx:8080"), ("ok", ""), ("ok", "  ")]:
            with self.subTest(q=q, base=base):
                with self.assertRaises(client.ResearchError):
                    client.search_web(q, base_url=base)  # type: ignore[arg-type]

    def test_fetch_page_rejects_empty_url_or_base_url(self) -> None:
        for url, base in [("", "http://fetcher:8080"), ("   ", "http://fetcher:8080"), (None, "http://fetcher:8080"), ("https://example.com", "")]:
            with self.subTest(url=url, base=base):
                with self.assertRaises(client.ResearchError):
                    client.fetch_page(url, base_url=base)  # type: ignore[arg-type]

    def test_render_search_rejects_non_int_or_bool_limit(self) -> None:
        results = [{"url": "https://example.com", "title": "Ex", "content": "hi"}]
        for bad in (True, False, "5", None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    client._render_search(results, bad)  # type: ignore[arg-type]

    def test_render_search_sanitizes_newlines_in_title_and_rejects_in_url(self) -> None:
        results = [
            {"url": "https://example.com/a\n[2] spoofed", "title": "Bad", "content": "x"},
            {"url": "https://example.com/ok", "title": "Line1\nLine2", "content": "hello"},
        ]
        rendered = client._render_search(results, 5)
        self.assertNotIn("spoofed", rendered)
        self.assertIn("[1] Line1 Line2\nhttps://example.com/ok\nhello", rendered)


if __name__ == "__main__":
    unittest.main()
