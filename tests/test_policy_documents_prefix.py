from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


def _load_documents():
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "policy" / "documents.py"
    spec = importlib.util.spec_from_file_location("_citadel_policy_documents_test_mod", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestPolicyDocumentsPrefix(unittest.TestCase):
    def test_uri_of_rejects_missing_document_prefix(self) -> None:
        mod = _load_documents()
        bare_encoded = mod.object_id("fs:runbooks/a.md").removeprefix(mod.PREFIX)
        for bad in (bare_encoded, "tenant:lab-a", ""):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    mod.uri_of(bad)

    def test_round_trip_valid_document_uri(self) -> None:
        mod = _load_documents()
        uri = "gh:repo@main:docs/guide.md"
        self.assertEqual(mod.uri_of(mod.object_id(uri)), uri)


if __name__ == "__main__":
    unittest.main()
