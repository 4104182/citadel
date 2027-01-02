from __future__ import annotations

import base64
import importlib.util
import unittest
from pathlib import Path

_MOD_PATH = Path(__file__).resolve().parent.parent / "src" / "citadel" / "policy" / "documents.py"
_SPEC = importlib.util.spec_from_file_location("citadel_policy_documents", _MOD_PATH)
assert _SPEC is not None and _SPEC.loader is not None
documents = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(documents)


class TestDocumentsUriOfValidation(unittest.TestCase):
    def test_roundtrip_valid_document_object_id(self) -> None:
        for uri in ("fs:runbooks/x.md", "gh:repo@main:docs/guide.md"):
            self.assertEqual(documents.uri_of(documents.object_id(uri)), uri)

    def test_rejects_object_without_document_prefix(self) -> None:
        encoded = base64.urlsafe_b64encode(b"fs:runbooks/x.md").decode("ascii").rstrip("=")
        with self.assertRaises(ValueError):
            documents.uri_of(encoded)
        with self.assertRaises(ValueError):
            documents.uri_of(f"tool:{encoded}")

    def test_rejects_empty_encoded_payload(self) -> None:
        with self.assertRaises(ValueError):
            documents.uri_of("document:")


if __name__ == "__main__":
    unittest.main()
