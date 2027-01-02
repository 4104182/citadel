"""Regression tests for citadel.reads.order_by normalization and unhashable sort."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _ensure_stub(name: str, attrs: dict[str, object] | None = None) -> None:
    if name in sys.modules:
        return
    try:
        if importlib.util.find_spec(name) is not None:
            return
    except (ImportError, ValueError):
        pass
    mod = types.ModuleType(name)
    for key, val in (attrs or {}).items():
        setattr(mod, key, val)
    sys.modules[name] = mod


def _load_reads():
    _ensure_stub("pydantic", {"BaseModel": type("BaseModel", (), {})})
    path = Path(__file__).resolve().parents[1] / "src" / "citadel" / "reads.py"
    spec = importlib.util.spec_from_file_location("citadel_reads_order_by_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestReadsOrderBy(unittest.TestCase):
    def test_whitelisted_and_unknown_sort(self) -> None:
        reads = _load_reads()
        self.assertEqual(reads.order_by(reads.RUN_SORTS, "created", "desc", "id"), "created_at DESC")
        self.assertEqual(reads.order_by(reads.RUN_SORTS, "unknown", "asc", "id"), "id ASC")

    def test_normalizes_direction_case_and_whitespace(self) -> None:
        reads = _load_reads()
        for raw_dir in ("DESC", " desc ", "\tDesc\n"):
            with self.subTest(raw_dir=raw_dir):
                self.assertEqual(
                    reads.order_by(reads.AUDIT_SORTS, "seq", raw_dir, "seq"),
                    "seq DESC",
                )

    def test_unhashable_or_non_string_sort_falls_back_to_default(self) -> None:
        reads = _load_reads()
        for bad_sort in (["seq"], {"a": 1}, None):
            with self.subTest(bad_sort=bad_sort):
                self.assertEqual(
                    reads.order_by(reads.AUDIT_SORTS, bad_sort, "asc", "seq"),
                    "seq ASC",
                )


if __name__ == "__main__":
    unittest.main()
