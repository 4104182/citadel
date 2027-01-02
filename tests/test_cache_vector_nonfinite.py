from __future__ import annotations

import importlib.util
import math
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "cache.py"


def _stub(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


def _load_module():
    psycopg_stub = _stub("psycopg", Error=Exception)
    psycopg_types_stub = _stub("psycopg.types")
    psycopg_json_stub = _stub("psycopg.types.json", Jsonb=lambda x: x)
    db_stub = _stub("citadel.db", tenant_connection=lambda *a, **kw: None)
    errors_stub = _stub("citadel.retrieval.errors", RetrievalUnavailable=RuntimeError)

    with mock.patch.dict(
        sys.modules,
        {
            "psycopg": psycopg_stub,
            "psycopg.types": psycopg_types_stub,
            "psycopg.types.json": psycopg_json_stub,
            "citadel.db": db_stub,
            "citadel.retrieval.errors": errors_stub,
        },
    ):
        spec = importlib.util.spec_from_file_location("cache_vector_nonfinite_test", MODULE_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(spec.name, None)
            raise
        return module


class _BadEmbedder:
    def __init__(self, vector):
        self._vector = vector

    def embed(self, texts):
        return [self._vector]


class TestCacheRejectNonFiniteVectors(unittest.TestCase):
    def test_vector_rejects_non_finite_and_bool_values(self) -> None:
        mod = _load_module()
        self.assertIsNone(mod._vector([1.0, float("nan")]))
        self.assertIsNone(mod._vector([float("inf"), 0.0]))
        self.assertIsNone(mod._vector([float("-inf"), 0.0]))
        self.assertIsNone(mod._vector([True, 1.0]))
        self.assertEqual(mod._vector([1, 2.5]), (1.0, 2.5))

    def test_embed_rejects_non_finite_and_bool_values(self) -> None:
        mod = _load_module()
        store = mod.InMemoryCacheStore()
        for bad in ([math.nan, 1.0], [math.inf, 0.0], [False, 1.0]):
            cache = mod.AnswerCache(backend=store, embedder=_BadEmbedder(bad), embedding_model="m")
            self.assertIsNone(cache._embed("hello"))
        good_cache = mod.AnswerCache(backend=store, embedder=_BadEmbedder([0.5, 1]), embedding_model="m")
        self.assertEqual(good_cache._embed("hello"), (0.5, 1.0))


if __name__ == "__main__":
    unittest.main()
