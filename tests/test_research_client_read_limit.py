"""Regression tests validating limit in citadel.research.client._read."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = _REPO_ROOT / "src" / "citadel" / "research" / "client.py"


def _load_client():
    net_stub = types.ModuleType("citadel.net")
    net_stub.open_url = lambda *a, **kw: None
    sys.modules.setdefault("citadel", types.ModuleType("citadel"))
    sys.modules["citadel.net"] = net_stub

    spec = importlib.util.spec_from_file_location("citadel_research_client_under_test", _MODULE_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


client = _load_client()


class _FakeResponse:
    def read(self, n: int = -1) -> bytes:
        return b"x" * 100 if n < 0 else b"x" * min(n, 100)


class TestResearchClientReadLimit(unittest.TestCase):
    def test_rejects_invalid_limit(self) -> None:
        for bad in (True, False, 0, -1, -100, 1.5, "10", None):
            with self.subTest(limit=bad):
                with self.assertRaises(ValueError):
                    client._read(_FakeResponse(), limit=bad)

    def test_accepts_positive_int_limit(self) -> None:
        self.assertEqual(client._read(_FakeResponse(), limit=16), b"x" * 16)


if __name__ == "__main__":
    unittest.main()
