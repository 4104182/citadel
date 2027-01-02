from __future__ import annotations

import importlib.util
import signal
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
        "_citadel_ingest_chunk_limit_test_mod",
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
            "_citadel_ingest_chunk_limit_test_mod", ingest_path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_ingest_chunk_limit_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


def _on_alarm(signum: int, frame: object) -> None:
    raise TimeoutError("chunk wrapping hung")


class TestIngestChunkLimit(unittest.TestCase):
    def test_rejects_non_positive_and_bool_limit(self) -> None:
        mod = _load_ingest()
        old_handler = signal.signal(signal.SIGALRM, _on_alarm)
        try:
            for bad_limit in (0, -1, False, True):
                with self.subTest(bad_limit=bad_limit):
                    signal.setitimer(signal.ITIMER_REAL, 0.2)
                    try:
                        with self.assertRaises(ValueError):
                            mod.chunks("hello world", bad_limit)
                    finally:
                        signal.setitimer(signal.ITIMER_REAL, 0)
        finally:
            signal.signal(signal.SIGALRM, old_handler)

    def test_rejects_invalid_limit_even_for_empty_text(self) -> None:
        mod = _load_ingest()
        with self.assertRaises(ValueError):
            mod.chunks("", 0)

    def test_wraps_long_block_with_positive_limit(self) -> None:
        mod = _load_ingest()
        self.assertEqual(mod.chunks("one two three four", 9), ["one two", "three", "four"])


if __name__ == "__main__":
    unittest.main()
