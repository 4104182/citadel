from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _load_bounds() -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "tools" / "bounds.py"
    spec = importlib.util.spec_from_file_location("_citadel_bounds_test_mod", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["_citadel_bounds_test_mod"] = module
    try:
        spec.loader.exec_module(module)
        return module
    finally:
        sys.modules.pop("_citadel_bounds_test_mod", None)


class TestBoundsLimitValidation(unittest.TestCase):
    def test_rejects_negative_and_bool_limit(self) -> None:
        mod = _load_bounds()
        for bad_limit in (-1, -100, False, True):
            with self.subTest(bad_limit=bad_limit):
                with self.assertRaises(ValueError):
                    mod.bound("hello world", limit=bad_limit)

    def test_allows_zero_limit(self) -> None:
        mod = _load_bounds()
        result = mod.bound("hello world", limit=0)
        self.assertEqual(result.text, "")
        self.assertEqual(result.kept_bytes, 0)
        self.assertTrue(result.truncated)

    def test_preserves_text_within_positive_limit(self) -> None:
        mod = _load_bounds()
        result = mod.bound("hello", limit=10)
        self.assertEqual(result.text, "hello")
        self.assertFalse(result.truncated)


if __name__ == "__main__":
    unittest.main()
