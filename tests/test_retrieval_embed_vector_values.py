"""Regression tests for invalid embedding vector elements in retrieval.embed._item()."""

from __future__ import annotations

import importlib.util
import math
import pathlib
import sys
import types
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "retrieval" / "embed.py"


class _RetrievalUnavailable(RuntimeError):
    pass


_citadel_stub = types.ModuleType("citadel")
_citadel_stub.net = types.SimpleNamespace(open_url=object())
_retrieval_stub = types.ModuleType("citadel.retrieval")
_errors_stub = types.ModuleType("citadel.retrieval.errors")
_errors_stub.RetrievalUnavailable = _RetrievalUnavailable
sys.modules.setdefault("citadel", _citadel_stub)
sys.modules.setdefault("citadel.net", _citadel_stub.net)
sys.modules.setdefault("citadel.retrieval", _retrieval_stub)
sys.modules["citadel.retrieval.errors"] = _errors_stub

_SPEC = importlib.util.spec_from_file_location("citadel_retrieval_embed_test_vals", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

_vectors = _MOD._vectors
RetrievalUnavailable = _MOD.RetrievalUnavailable


class TestEmbedVectorValues(unittest.TestCase):
    def test_valid_numeric_vector_succeeds(self) -> None:
        body = {"data": [{"index": 0, "embedding": [1, 0.5, -0.25]}]}
        self.assertEqual(_vectors(body, expected=1), [[1.0, 0.5, -0.25]])

    def test_bool_element_is_rejected(self) -> None:
        body = {"data": [{"index": 0, "embedding": [0.1, True]}]}
        with self.assertRaises(RetrievalUnavailable):
            _vectors(body, expected=1)

    def test_nonfinite_element_is_rejected(self) -> None:
        for bad in (math.nan, math.inf, -math.inf):
            body = {"data": [{"index": 0, "embedding": [0.1, bad]}]}
            with self.assertRaises(RetrievalUnavailable):
                _vectors(body, expected=1)

    def test_string_element_is_rejected(self) -> None:
        body = {"data": [{"index": 0, "embedding": [0.1, "0.2"]}]}
        with self.assertRaises(RetrievalUnavailable):
            _vectors(body, expected=1)


if __name__ == "__main__":
    unittest.main()
