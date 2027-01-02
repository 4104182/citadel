from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "tools" / "bounds.py"

spec = importlib.util.spec_from_file_location("citadel.tools.bounds", MODULE_PATH)
assert spec and spec.loader
bounds = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = bounds
spec.loader.exec_module(bounds)


class BoundsHardeningTests(unittest.TestCase):
    def test_bound_never_exceeds_limit_with_multibyte_tail_expansion(self) -> None:
        # 2-byte UTF-8 chars ("é") cause replacement-char expansion (1 -> 3 bytes)
        # when a tail slice lands mid-codepoint. When head_budget shrinks to 0,
        # the loop previously broke with len(encoded) > limit.
        text = "é" * 500
        for limit in range(1, 160):
            with self.subTest(limit=limit):
                result = bounds.bound(text, limit=limit)
                encoded_len = len(result.text.encode("utf-8"))
                self.assertLessEqual(
                    encoded_len,
                    limit,
                    f"limit={limit} produced {encoded_len} bytes",
                )
                self.assertEqual(result.kept_bytes, encoded_len)

    def test_bound_never_exceeds_limit_with_4byte_emoji(self) -> None:
        text = "🔥" * 300
        for limit in range(0, 160):
            with self.subTest(limit=limit):
                result = bounds.bound(text, limit=limit)
                encoded_len = len(result.text.encode("utf-8"))
                self.assertLessEqual(encoded_len, limit)
                self.assertEqual(result.kept_bytes, encoded_len)

    def test_bound_and_digest_reject_non_string_text(self) -> None:
        for bad in (None, b"abc", 123):
            with self.subTest(bad=bad):
                with self.assertRaises(TypeError):
                    bounds.bound(bad)  # type: ignore[arg-type]
                with self.assertRaises(TypeError):
                    bounds.digest(bad)  # type: ignore[arg-type]

    def test_bound_preserves_ascii_within_limit(self) -> None:
        result = bounds.bound("hello", limit=10)
        self.assertEqual(result.text, "hello")
        self.assertFalse(result.truncated)
        self.assertEqual(result.kept_bytes, 5)


if __name__ == "__main__":
    unittest.main()
