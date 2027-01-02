"""Regression tests for acl_filter() and _dense() validation in retrieval.query."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest
from typing import Any

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_MOD_PATH = _REPO_ROOT / "src" / "citadel" / "retrieval" / "query.py"


def _load_query() -> types.ModuleType:
    name = "citadel_retrieval_query_acl_dense_test"
    names = (
        "qdrant_client",
        "citadel",
        "citadel.entitlements",
        "citadel.retrieval",
        "citadel.retrieval.embed",
        "citadel.retrieval.errors",
        "citadel.retrieval.ingest",
        "citadel.retrieval.rerank",
        "citadel.retrieval.types",
        name,
    )
    saved = {k: sys.modules.get(k) for k in names}
    try:
        mod_qdrant = types.ModuleType("qdrant_client")
        mod_qdrant.QdrantClient = object  # type: ignore[attr-defined]
        mod_models = types.SimpleNamespace(
            Filter=lambda **kw: ("Filter", kw),
            FieldCondition=lambda **kw: ("FieldCondition", kw),
            MatchAny=lambda **kw: ("MatchAny", kw),
            ScoredPoint=object,
        )
        mod_qdrant.models = mod_models  # type: ignore[attr-defined]

        pkg_citadel = types.ModuleType("citadel")
        mod_ent = types.ModuleType("citadel.entitlements")
        mod_ent.Entitlements = object  # type: ignore[attr-defined]
        pkg_ret = types.ModuleType("citadel.retrieval")
        mod_embed = types.ModuleType("citadel.retrieval.embed")
        mod_embed.Embedder = object  # type: ignore[attr-defined]
        mod_errors = types.ModuleType("citadel.retrieval.errors")
        mod_errors.QueryRefused = type("QueryRefused", (RuntimeError,), {})  # type: ignore[attr-defined]
        mod_errors.RetrievalUnavailable = type("RetrievalUnavailable", (RuntimeError,), {})  # type: ignore[attr-defined]
        mod_ingest = types.ModuleType("citadel.retrieval.ingest")
        mod_ingest.DENSE = "dense"  # type: ignore[attr-defined]
        mod_ingest.SPARSE = "sparse"  # type: ignore[attr-defined]
        mod_ingest.collection_name = lambda t: f"c-{t}"  # type: ignore[attr-defined]
        mod_ingest.sparse = lambda t: None  # type: ignore[attr-defined]
        mod_rerank = types.ModuleType("citadel.retrieval.rerank")
        mod_rerank.Reranker = object  # type: ignore[attr-defined]
        mod_types = types.ModuleType("citadel.retrieval.types")
        mod_types.CANDIDATES = 10  # type: ignore[attr-defined]
        mod_types.MIN_SCORE = 0.0  # type: ignore[attr-defined]
        mod_types.TOP_K = 5  # type: ignore[attr-defined]

        sys.modules["qdrant_client"] = mod_qdrant
        sys.modules["citadel"] = pkg_citadel
        sys.modules["citadel.entitlements"] = mod_ent
        sys.modules["citadel.retrieval"] = pkg_ret
        sys.modules["citadel.retrieval.embed"] = mod_embed
        sys.modules["citadel.retrieval.errors"] = mod_errors
        sys.modules["citadel.retrieval.ingest"] = mod_ingest
        sys.modules["citadel.retrieval.rerank"] = mod_rerank
        sys.modules["citadel.retrieval.types"] = mod_types

        spec = importlib.util.spec_from_file_location(name, _MOD_PATH)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, prev in saved.items():
            if prev is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = prev


query = _load_query()


class _FakeEmbedder:
    def __init__(self, vectors: Any) -> None:
        self._vectors = vectors

    def embed(self, _texts: list[str]) -> Any:
        return self._vectors


class TestRetrievalQueryAclAndDense(unittest.TestCase):
    def test_acl_filter_accepts_valid_tags(self) -> None:
        flt = query.acl_filter(["tenant:lab-a", "role:ops"])
        self.assertEqual(flt[0], "Filter")

    def test_acl_filter_rejects_bare_string_and_invalid_tags(self) -> None:
        for bad in ("tenant:lab-a", b"tenant:lab-a", [""], ["   "], ["tenant:lab-a", 123]):
            with self.subTest(tags=bad):
                with self.assertRaises(query.QueryRefused):
                    query.acl_filter(bad)  # type: ignore[arg-type]

    def test_dense_accepts_finite_numeric_vector(self) -> None:
        self.assertEqual(query._dense(_FakeEmbedder([[0.1, -0.2, 1]]), "hi"), [0.1, -0.2, 1])

    def test_dense_rejects_non_finite_bool_or_non_numeric_elements(self) -> None:
        for bad in (
            [[float("nan"), 0.1]],
            [[float("inf"), 0.1]],
            [[True, 0.1]],
            [["0.1", 0.2]],
            "not-a-vector",
        ):
            with self.subTest(vectors=bad):
                with self.assertRaises(query.RetrievalUnavailable):
                    query._dense(_FakeEmbedder(bad), "hi")


if __name__ == "__main__":
    unittest.main()
