from __future__ import annotations

import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from urllib.request import Request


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
        "_citadel_ingest_test_mod",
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

        spec = importlib.util.spec_from_file_location("_citadel_ingest_test_mod", ingest_path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_ingest_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class _FakeResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload
        self.read_args: list[int | None] = []

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, amt: int | None = None) -> bytes:
        self.read_args.append(amt)
        if amt is None:
            return self._payload
        return self._payload[:amt]


class TestIngestGithubJsonBound(unittest.TestCase):
    def test_accepts_bounded_valid_json(self) -> None:
        mod = _load_ingest()
        resp = _FakeResponse(json.dumps({"tree": []}).encode("utf-8"))
        mod.net.open_url = lambda *args, **kwargs: resp

        result = mod._github_json(Request("https://api.github.com/repos/o/r/git/trees/m"), None)
        self.assertEqual(result, {"tree": []})
        self.assertEqual(resp.read_args, [mod.MAX_GITHUB_JSON_BYTES + 1])

    def test_refuses_oversized_github_json(self) -> None:
        mod = _load_ingest()
        oversized = b'{"x":"' + b"a" * (mod.MAX_GITHUB_JSON_BYTES + 1) + b'"}'
        resp = _FakeResponse(oversized)
        mod.net.open_url = lambda *args, **kwargs: resp

        with self.assertRaises(mod.IngestRefused) as ctx:
            mod._github_json(Request("https://api.github.com/repos/o/r/git/trees/m"), None)
        self.assertIn("exceeded", str(ctx.exception))
        self.assertEqual(resp.read_args, [mod.MAX_GITHUB_JSON_BYTES + 1])


if __name__ == "__main__":
    unittest.main()
