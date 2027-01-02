from __future__ import annotations

import base64
import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _load_ingest() -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    ingest_path = repo_root / "src" / "citadel" / "retrieval" / "ingest.py"

    saved: dict[str, types.ModuleType | None] = {}
    names = [
        "qdrant_client",
        "citadel",
        "citadel.dlp",
        "citadel.env",
        "citadel.net",
        "citadel.retrieval",
        "citadel.retrieval.corpus",
        "citadel.retrieval.embed",
        "citadel.retrieval.errors",
        "_citadel_ingest_blob_size_test_mod",
    ]
    for name in names:
        saved[name] = sys.modules.get(name)

    try:
        mod_qdrant = types.ModuleType("qdrant_client")
        mod_qdrant.QdrantClient = object
        mod_qdrant.models = types.SimpleNamespace()

        pkg_citadel = types.ModuleType("citadel")
        mod_dlp = types.ModuleType("citadel.dlp")
        mod_env = types.ModuleType("citadel.env")
        mod_net = types.ModuleType("citadel.net")
        mod_net.open_url = lambda *args, **kwargs: None
        pkg_citadel.dlp = mod_dlp
        pkg_citadel.env = mod_env
        pkg_citadel.net = mod_net

        pkg_retrieval = types.ModuleType("citadel.retrieval")
        mod_corpus = types.ModuleType("citadel.retrieval.corpus")
        for fn in (
            "indexed_chunks",
            "prune_revisions",
            "prune_sources",
            "stale_revisions",
            "stale_sources",
        ):
            setattr(mod_corpus, fn, lambda *args, **kwargs: None)

        mod_embed = types.ModuleType("citadel.retrieval.embed")
        mod_embed.Embedder = object
        mod_embed.OmniRouteEmbedder = object

        mod_errors = types.ModuleType("citadel.retrieval.errors")
        mod_errors.RetrievalUnavailable = type("RetrievalUnavailable", (Exception,), {})

        sys.modules["qdrant_client"] = mod_qdrant
        sys.modules["citadel"] = pkg_citadel
        sys.modules["citadel.dlp"] = mod_dlp
        sys.modules["citadel.env"] = mod_env
        sys.modules["citadel.net"] = mod_net
        sys.modules["citadel.retrieval"] = pkg_retrieval
        sys.modules["citadel.retrieval.corpus"] = mod_corpus
        sys.modules["citadel.retrieval.embed"] = mod_embed
        sys.modules["citadel.retrieval.errors"] = mod_errors

        spec = importlib.util.spec_from_file_location(
            "_citadel_ingest_blob_size_test_mod", ingest_path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_ingest_blob_size_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class TestIngestBlobSize(unittest.TestCase):
    def test_skips_invalid_blob_sizes_without_fetching(self) -> None:
        mod = _load_ingest()
        called = False

        def fail_fetch(*args: object, **kwargs: object) -> None:
            nonlocal called
            called = True
            raise AssertionError("should not fetch blob for invalid size")

        mod._github_json = fail_fetch

        for bad_size in (True, False, -1, 1.5, "10", None):
            entry = {"type": "blob", "sha": "abc", "path": "doc.md", "size": bad_size}
            with self.subTest(bad_size=bad_size):
                self.assertIsNone(mod._blob_text("o/r", entry, {}, None))
                self.assertFalse(called)

    def test_fetches_valid_blob_size(self) -> None:
        mod = _load_ingest()
        encoded = base64.b64encode(b"hello").decode("ascii")
        mod._github_json = lambda *args, **kwargs: {"encoding": "base64", "content": encoded}

        entry = {"type": "blob", "sha": "abc", "path": "doc.md", "size": 5}
        self.assertEqual(mod._blob_text("o/r", entry, {}, None), "hello")


if __name__ == "__main__":
    unittest.main()
