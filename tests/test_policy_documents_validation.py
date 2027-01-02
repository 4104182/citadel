from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
spec = importlib.util.spec_from_file_location(
    "policy_documents", SRC / "citadel" / "policy" / "documents.py"
)
assert spec and spec.loader
documents = importlib.util.module_from_spec(spec)
sys.modules["policy_documents"] = documents
spec.loader.exec_module(documents)


class PolicyDocumentsValidationTests(unittest.TestCase):
    def test_roundtrip_valid_uri(self) -> None:
        uri = "gh:org/repo@main:docs/runbook.md"
        obj = documents.object_id(uri)
        self.assertTrue(obj.startswith("document:"))
        self.assertEqual(documents.uri_of(obj), uri)

    def test_object_id_rejects_empty_or_blank_uri(self) -> None:
        for bad in ("", "   ", "\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                documents.object_id(bad)

    def test_uri_of_rejects_empty_suffix(self) -> None:
        with self.assertRaises(ValueError):
            documents.uri_of("document:")

    def test_uri_of_rejects_invalid_base64url_characters(self) -> None:
        valid = documents.object_id("fs:runbooks/a.md")
        tampered = valid[:12] + "!@#" + valid[12:]
        with self.assertRaises(ValueError):
            documents.uri_of(tampered)

    def test_uri_of_rejects_padding_characters(self) -> None:
        valid = documents.object_id("fs:runbooks/a.md")
        with self.assertRaises(ValueError):
            documents.uri_of(valid + "=")


if __name__ == "__main__":
    unittest.main()
