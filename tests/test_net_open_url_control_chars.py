from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from urllib.request import Request


def _load_net():
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "net.py"
    spec = importlib.util.spec_from_file_location("_citadel_net_ctrl_test_mod", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestNetOpenUrlControlChars(unittest.TestCase):
    def test_refuses_url_with_control_characters(self) -> None:
        mod = _load_net()
        called: list[str] = []

        def fake_opener(req: Request, *, timeout: float) -> object:
            called.append(req.full_url)
            return object()

        for bad in (
            "http://example.com\r\nX-Injected: 1",
            "https://example.com/a\nb",
            "https://example.com/\x00path",
            "https://example.com/\tpath",
            "https://example.com/\x7fpath",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(mod.UnsafeUrl):
                    mod.open_url(Request(bad), timeout=5, opener=fake_opener)
        self.assertEqual(called, [])

    def test_allows_clean_http_url(self) -> None:
        mod = _load_net()
        seen: list[str] = []

        def fake_opener(req: Request, *, timeout: float) -> object:
            seen.append(req.full_url)
            return object()

        mod.open_url(Request("https://example.com/a?b=1"), timeout=5, opener=fake_opener)
        self.assertEqual(seen, ["https://example.com/a?b=1"])


if __name__ == "__main__":
    unittest.main()
