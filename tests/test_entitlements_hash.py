from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "entitlements.py"


def _load_module():
    errors_stub = types.ModuleType("citadel.retrieval.errors")
    errors_stub.QueryRefused = ValueError

    with mock.patch.dict(sys.modules, {"citadel.retrieval.errors": errors_stub}):
        spec = importlib.util.spec_from_file_location("entitlements_hash_test", MODULE_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(spec.name, None)
            raise
        return module


class TestEntitlementsFilterSetHash(unittest.TestCase):
    def test_newline_in_tag_does_not_collide_with_separate_tags(self) -> None:
        mod = _load_module()
        combined = mod.Entitlements(tags=("doc:a\ndoc:b", "tenant:t1"))
        separate = mod.Entitlements(tags=("doc:a", "doc:b", "tenant:t1"))
        self.assertNotEqual(combined.filter_set_hash, separate.filter_set_hash)

    def test_order_and_duplicate_insensitive(self) -> None:
        mod = _load_module()
        first = mod.Entitlements(tags=("doc:b", "tenant:t1", "doc:a"))
        second = mod.Entitlements(tags=("tenant:t1", "doc:a", "doc:b", "doc:a"))
        self.assertTrue(first.filter_set_hash.startswith("sha256:"))
        self.assertEqual(first.filter_set_hash, second.filter_set_hash)


if __name__ == "__main__":
    unittest.main()
