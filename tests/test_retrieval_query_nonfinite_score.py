from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest
from dataclasses import dataclass

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC_ROOT = _REPO_ROOT / "src"


def _load_query() -> types.ModuleType:
    """Load citadel.retrieval.query directly without requiring optional packages."""
    mod_name = "citadel_retrieval_query_under_test"
    if mod_name in sys.modules:
        return sys.modules[mod_name]

    created_stubs: list[str] = []

    def _ensure_stub(name: str, module: types.ModuleType) -> None:
        if name not in sys.modules:
            sys.modules[name] = module
            created_stubs.append(name)

    qdrant_stub = types.ModuleType("qdrant_client")
    qdrant_stub.QdrantClient = object  # type: ignore[attr-defined]
    qdrant_stub.models = types.SimpleNamespace()  # type: ignore[attr-defined]
    _ensure_stub("qdrant_client", qdrant_stub)

    citadel_pkg = types.ModuleType("citadel")
    citadel_pkg.__path__ = [str(_SRC_ROOT / "citadel")]  # type: ignore[attr-defined]
    _ensure_stub("citadel", citadel_pkg)

    ent_stub = types.ModuleType("citadel.entitlements")
    ent_stub.Entitlements = object  # type: ignore[attr-defined]
    _ensure_stub("citadel.entitlements", ent_stub)

    ret_pkg = types.ModuleType("citadel.retrieval")
    ret_pkg.__path__ = [str(_SRC_ROOT / "citadel" / "retrieval")]  # type: ignore[attr-defined]
    _ensure_stub("citadel.retrieval", ret_pkg)

    embed_stub = types.ModuleType("citadel.retrieval.embed")
    embed_stub.Embedder = object  # type: ignore[attr-defined]
    _ensure_stub("citadel.retrieval.embed", embed_stub)

    errors_stub = types.ModuleType("citadel.retrieval.errors")
    errors_stub.QueryRefused = RuntimeError  # type: ignore[attr-defined]
    errors_stub.RetrievalUnavailable = RuntimeError  # type: ignore[attr-defined]
    _ensure_stub("citadel.retrieval.errors", errors_stub)

    ingest_stub = types.ModuleType("citadel.retrieval.ingest")
    ingest_stub.DENSE = "dense"  # type: ignore[attr-defined]
    ingest_stub.SPARSE = "sparse"  # type: ignore[attr-defined]
    ingest_stub.collection_name = lambda tenant_id: f"c_{tenant_id}"  # type: ignore[attr-defined]
    ingest_stub.sparse = lambda text: {}  # type: ignore[attr-defined]
    _ensure_stub("citadel.retrieval.ingest", ingest_stub)

    rerank_stub = types.ModuleType("citadel.retrieval.rerank")
    rerank_stub.Reranker = object  # type: ignore[attr-defined]
    _ensure_stub("citadel.retrieval.rerank", rerank_stub)

    types_stub = types.ModuleType("citadel.retrieval.types")
    types_stub.CANDIDATES = 20  # type: ignore[attr-defined]
    types_stub.MIN_SCORE = 0.2  # type: ignore[attr-defined]
    types_stub.TOP_K = 5  # type: ignore[attr-defined]
    _ensure_stub("citadel.retrieval.types", types_stub)

    spec = importlib.util.spec_from_file_location(
        mod_name,
        _SRC_ROOT / "citadel" / "retrieval" / "query.py",
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    try:
        spec.loader.exec_module(mod)
    finally:
        for name in reversed(created_stubs):
            sys.modules.pop(name, None)

    return mod


query_mod = _load_query()


@dataclass(frozen=True)
class _FakeCandidate:
    chunk_id: str
    source_uri: str
    revision: str
    text: str


class _FakeReranker:
    def __init__(self, ranked: list[tuple[int, float]]) -> None:
        self._ranked = ranked

    def rerank(self, query: str, texts: list[str], top_n: int) -> list[tuple[int, float]]:
        return self._ranked


class RetrievalQueryNonFiniteScoreTests(unittest.TestCase):
    def test_filters_non_finite_rerank_scores(self) -> None:
        candidates = [
            _FakeCandidate("c1", "doc://1", "r1", "finite good"),
            _FakeCandidate("c2", "doc://2", "r2", "pos inf"),
            _FakeCandidate("c3", "doc://3", "r3", "nan score"),
            _FakeCandidate("c4", "doc://4", "r4", "neg inf"),
        ]
        request = query_mod.SearchRequest(tenant_id="t1", query="hello", top_k=4)
        reranker = _FakeReranker([
            (0, 0.8),
            (1, float("inf")),
            (2, float("nan")),
            (3, float("-inf")),
        ])
        chunks = query_mod._ranked(request, "hello", candidates, reranker, None)
        self.assertEqual([c.citation.chunk_id for c in chunks], ["c1"])


if __name__ == "__main__":
    unittest.main()
