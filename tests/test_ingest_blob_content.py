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
        "_citadel_ingest_blob_content_test_mod",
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
            "_citadel_ingest_blob_content_test_mod", ingest_path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_ingest_blob_content_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class TestIngestBlobContent(unittest.TestCase):
    def test_refuses_missing_or_non_string_content(self) -> None:
        mod = _load_ingest()
        entry = {"type": "blob", "sha": "abc", "path": "doc.md", "size": 5}

        for bad_blob in (
            {"encoding": "base64"},
            {"encoding": "base64", "content": None},
            {"encoding": "base64", "content": 123},
            {"encoding": "base64", "content": ["a"]},
        ):
            mod._github_json = lambda *args, _b=bad_blob, **kwargs: _b
            with self.subTest(bad_blob=bad_blob):
                with self.assertRaises(mod.IngestRefused) as ctx:
                    mod._blob_text("o/r", entry, {}, None)
                self.assertIn("no base64 content", str(ctx.exception))

    def test_decodes_valid_base64_string_content(self) -> None:
        mod = _load_ingest()
        encoded = base64.b64encode(b"hello").decode("ascii")
        mod._github_json = lambda *args, **kwargs: {"encoding": "base64", "content": encoded}

        entry = {"type": "blob", "sha": "abc", "path": "doc.md", "size": 5}
        self.assertEqual(mod._blob_text("o/r", entry, {}, None), "hello")


if __name__ == "__main__":
    unittest.main()
