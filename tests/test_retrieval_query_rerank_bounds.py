from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "retrieval" / "query.py"


def _stub(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


def _load_module():
    class _Citation:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class _RetrievedChunk:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    stubs = {
        "qdrant_client": _stub("qdrant_client", QdrantClient=object, models=types.SimpleNamespace()),
        "citadel.entitlements": _stub("citadel.entitlements", Entitlements=object),
        "citadel.retrieval.embed": _stub("citadel.retrieval.embed", Embedder=object),
        "citadel.retrieval.errors": _stub("citadel.retrieval.errors", QueryRefused=ValueError, RetrievalUnavailable=RuntimeError),
        "citadel.retrieval.ingest": _stub("citadel.retrieval.ingest", DENSE="dense", SPARSE="sparse", collection_name=lambda t: t, sparse=lambda t: None),
        "citadel.retrieval.rerank": _stub("citadel.retrieval.rerank", Reranker=object),
        "citadel.retrieval.sparse": _stub("citadel.retrieval.sparse", sparse_vector=lambda t: None),
        "citadel.retrieval.types": _stub(
            "citadel.retrieval.types",
            CANDIDATES=10,
            MIN_SCORE=0.1,
            TOP_K=5,
            Citation=_Citation,
            RetrievedChunk=_RetrievedChunk,
        ),
    }
    with mock.patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location("retrieval_query_bounds_test", MODULE_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(spec.name, None)
            raise
        return module


class _BadReranker:
    def __init__(self, ranked):
        self._ranked = ranked

    def rerank(self, query, texts, top_n):
        return self._ranked


class TestRetrievalQueryRerankBounds(unittest.TestCase):
    def test_drops_negative_out_of_bounds_and_bool_indices(self) -> None:
        mod = _load_module()
        candidates = [
            types.SimpleNamespace(chunk_id="c0", source_uri="u0", revision="r0", text="first"),
            types.SimpleNamespace(chunk_id="c1", source_uri="u1", revision="r1", text="second"),
        ]
        request = types.SimpleNamespace(top_k=5)
        reranker = _BadReranker([(-1, 0.99), (2, 0.95), (True, 0.90), (0, 0.80), (1, True)])
        chunks = mod._ranked(request, "q", candidates, reranker, None)
        self.assertEqual([c.citation.chunk_id for c in chunks], ["c0"])


if __name__ == "__main__":
    unittest.main()
