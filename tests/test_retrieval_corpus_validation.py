from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "retrieval" / "corpus.py"


def _load_corpus():
    qdrant_mod = types.ModuleType("qdrant_client")
    models_mod = types.ModuleType("qdrant_client.models")

    class MatchValue:
        def __init__(self, value):
            self.value = value

    class FieldCondition:
        def __init__(self, key, match):
            self.key = key
            self.match = match

    class Filter:
        def __init__(self, must):
            self.must = must

    models_mod.MatchValue = MatchValue
    models_mod.FieldCondition = FieldCondition
    models_mod.Filter = Filter
    qdrant_mod.models = models_mod

    prev = {k: sys.modules.get(k) for k in ("qdrant_client", "qdrant_client.models")}
    sys.modules["qdrant_client"] = qdrant_mod
    sys.modules["qdrant_client.models"] = models_mod
    try:
        spec = importlib.util.spec_from_file_location("citadel.retrieval.corpus", MODULE_PATH)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel.retrieval.corpus"] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, v in prev.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


corpus = _load_corpus()


class _FakeClient:
    def __init__(self) -> None:
        self.deletes: list[tuple[str, object]] = []

    def delete(self, *, collection_name: str, points_selector: object, wait: bool) -> None:
        self.deletes.append((collection_name, points_selector))


class RetrievalCorpusValidationTests(unittest.TestCase):
    def test_stale_revisions_deduplicates_pairs(self) -> None:
        indexed = [("fs:a.md", "r1"), ("fs:a.md", "r1"), ("fs:b.md", "r2")]
        current = {"fs:a.md": "r3", "fs:b.md": "r2"}
        self.assertEqual(corpus.stale_revisions(indexed, current), [("fs:a.md", "r1")])

    def test_stale_sources_ignores_non_string_entries(self) -> None:
        indexed = [None, 123, "fs:old.md", "repo:x", "fs:keep.md"]
        self.assertEqual(corpus.stale_sources(indexed, ["fs:keep.md"]), ["fs:old.md"])  # type: ignore[arg-type]

    def test_stale_revisions_ignores_non_string_uri_or_rev(self) -> None:
        indexed = [(None, "r1"), ("fs:a.md", None), ("fs:a.md", "r1")]
        current = {"fs:a.md": "r2"}
        self.assertEqual(corpus.stale_revisions(indexed, current), [("fs:a.md", "r1")])  # type: ignore[arg-type]

    def test_prune_sources_rejects_empty_or_non_string_inputs(self) -> None:
        client = _FakeClient()
        with self.assertRaises(ValueError):
            corpus.prune_sources(client, "", ["fs:a.md"])
        for bad_uri in ("", "   ", None):
            with self.subTest(bad_uri=bad_uri):
                with self.assertRaises(ValueError):
                    corpus.prune_sources(client, "docs", [bad_uri])  # type: ignore[list-item]
        self.assertEqual(client.deletes, [])

    def test_prune_revisions_rejects_empty_or_non_string_inputs(self) -> None:
        client = _FakeClient()
        with self.assertRaises(ValueError):
            corpus.prune_revisions(client, "  ", [("fs:a.md", "r1")])
        for uri, rev in [("", "r1"), ("fs:a.md", ""), ("fs:a.md", "  "), (None, "r1"), ("fs:a.md", 123)]:
            with self.subTest(uri=uri, rev=rev):
                with self.assertRaises(ValueError):
                    corpus.prune_revisions(client, "docs", [(uri, rev)])  # type: ignore[list-item]
        self.assertEqual(client.deletes, [])

    def test_indexed_chunks_rejects_empty_collection(self) -> None:
        client = _FakeClient()
        for bad in ("", "   ", None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    corpus.indexed_chunks(client, bad)  # type: ignore[arg-type]

    def test_prune_sources_and_revisions_valid(self) -> None:
        client = _FakeClient()
        with patch("builtins.print"):
            self.assertEqual(corpus.prune_sources(client, "docs", ["fs:old.md"]), 1)
            self.assertEqual(corpus.prune_revisions(client, "docs", [("fs:a.md", "abcdef1234567890")]), 1)
        self.assertEqual(len(client.deletes), 2)


if __name__ == "__main__":
    unittest.main()
