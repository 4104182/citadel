"""Regression tests for invalid embedder vectors in cache.AnswerCache._embed()."""

from __future__ import annotations

import importlib.util
import math
import pathlib
import sys
import types
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "cache.py"


def _ensure_stub(name: str, **attrs: object) -> types.ModuleType:
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod
    return mod


_ensure_stub("psycopg", Connection=object)
_ensure_stub("psycopg.rows", dict_row=object)
_ensure_stub("psycopg.types")
_ensure_stub("psycopg.types.json", Jsonb=object)
_ensure_stub("citadel")
_ensure_stub("citadel.db", tenant_connection=object())
_ensure_stub("citadel.entitlements", Entitlements=object)
_ensure_stub("citadel.retrieval")
_ensure_stub("citadel.retrieval.embed", Embedder=object)
_ensure_stub("citadel.retrieval.errors", RetrievalUnavailable=RuntimeError)

_SPEC = importlib.util.spec_from_file_location("citadel_cache_test_embed", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

AnswerCache = _MOD.AnswerCache


class _FakeEmbedder:
    def __init__(self, vectors: list[list[object]]) -> None:
        self._vectors = vectors

    def embed(self, texts: list[str]) -> list[list[object]]:
        return self._vectors


class TestCacheEmbedValidation(unittest.TestCase):
    def test_valid_vector_returns_float_tuple(self) -> None:
        cache = AnswerCache(backend=object(), embedder=_FakeEmbedder([[1, 0.5, -0.25]]))
        self.assertEqual(cache._embed("hello"), (1.0, 0.5, -0.25))

    def test_bool_vector_element_returns_none(self) -> None:
        cache = AnswerCache(backend=object(), embedder=_FakeEmbedder([[0.1, True]]))
        self.assertIsNone(cache._embed("hello"))

    def test_nonfinite_vector_element_returns_none(self) -> None:
        for bad in (math.nan, math.inf, -math.inf):
            cache = AnswerCache(backend=object(), embedder=_FakeEmbedder([[0.1, bad]]))
            self.assertIsNone(cache._embed("hello"))

    def test_string_vector_element_returns_none(self) -> None:
        cache = AnswerCache(backend=object(), embedder=_FakeEmbedder([[0.1, "0.2"]]))
        self.assertIsNone(cache._embed("hello"))


if __name__ == "__main__":
    unittest.main()
