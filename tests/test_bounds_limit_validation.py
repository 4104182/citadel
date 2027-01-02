from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_MOD_PATH = _ROOT / "src" / "citadel" / "tools" / "bounds.py"


def _load_bounds() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("bounds_under_test", _MOD_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


bounds = _load_bounds()


class BoundsLimitValidationTests(unittest.TestCase):
    def test_rejects_bool_limit(self) -> None:
        with self.assertRaises(ValueError):
            bounds.bound("hello", limit=True)
        with self.assertRaises(ValueError):
            bounds.bound("hello", limit=False)

    def test_rejects_negative_limit(self) -> None:
        with self.assertRaises(ValueError):
            bounds.bound("hello world", limit=-1)

    def test_zero_limit_returns_empty_with_digest(self) -> None:
        result = bounds.bound("hello", limit=0)
        self.assertEqual(result.text, "")
        self.assertEqual(result.original_bytes, 5)
        self.assertEqual(result.kept_bytes, 0)
        self.assertTrue(result.truncated)
        self.assertEqual(result.omitted_bytes, 5)

    def test_positive_limit_still_bounds_output(self) -> None:
        result = bounds.bound("hello world", limit=5)
        self.assertEqual(result.text, "hello")
        self.assertEqual(result.kept_bytes, 5)
        self.assertTrue(result.truncated)


if __name__ == "__main__":
    unittest.main()
