from __future__ import annotations

import unittest

from citadel.entitlements import Entitlements
from citadel.retrieval.errors import QueryRefused


class TestEntitlementsValidation(unittest.TestCase):
    def test_accepts_own_tenant_and_doc_tags(self) -> None:
        resolved = Entitlements.for_run(["doc:fs:runbooks/x.md", "tenant:lab-a"], "lab-a")
        self.assertEqual(resolved.tags, ("doc:fs:runbooks/x.md", "tenant:lab-a"))

    def test_rejects_foreign_tenant_tag(self) -> None:
        with self.assertRaises(QueryRefused):
            Entitlements.for_run(["tenant:lab-a", "tenant:victim"], "lab-a")

    def test_rejects_missing_own_tenant_tag(self) -> None:
        with self.assertRaises(QueryRefused):
            Entitlements.for_run(["doc:fs:runbooks/x.md"], "lab-a")

    def test_rejects_newline_or_empty_or_non_string_tags(self) -> None:
        for bad in (
            ["tenant:lab-a", "doc:a\ndoc:b"],
            ["tenant:lab-a", "doc:a\rdoc:b"],
            ["tenant:lab-a", ""],
            ["tenant:lab-a", 123],  # type: ignore[list-item]
        ):
            with self.subTest(bad=bad), self.assertRaises(QueryRefused):
                Entitlements.for_run(bad, "lab-a")


if __name__ == "__main__":
    unittest.main()
