"""Regression tests for invalid elements in cache._vector()."""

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

_SPEC = importlib.util.spec_from_file_location("citadel_cache_test_vector", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

_vector = _MOD._vector


class TestCacheVectorValidation(unittest.TestCase):
    def test_valid_numeric_list_returns_float_tuple(self) -> None:
        self.assertEqual(_vector([1, 0.5, -0.25]), (1.0, 0.5, -0.25))

    def test_empty_or_non_list_returns_none(self) -> None:
        self.assertIsNone(_vector([]))
        self.assertIsNone(_vector(None))
        self.assertIsNone(_vector("abc"))

    def test_bool_element_returns_none(self) -> None:
        self.assertIsNone(_vector([0.1, True]))
        self.assertIsNone(_vector([False, 0.2]))

    def test_nonfinite_element_returns_none(self) -> None:
        self.assertIsNone(_vector([0.1, math.nan]))
        self.assertIsNone(_vector([0.1, math.inf]))
        self.assertIsNone(_vector([0.1, -math.inf]))

    def test_string_element_returns_none(self) -> None:
        self.assertIsNone(_vector([0.1, "0.2"]))
        self.assertIsNone(_vector([0.1, "bad"]))


if __name__ == "__main__":
    unittest.main()
