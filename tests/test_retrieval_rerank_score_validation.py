"""Regression tests for boolean and non-finite scores in retrieval.rerank._scores()."""

from __future__ import annotations

import importlib.util
import math
import pathlib
import sys
import types
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "retrieval" / "rerank.py"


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

_SPEC = importlib.util.spec_from_file_location("citadel_retrieval_rerank_test_score", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

_scores = _MOD._scores
RetrievalUnavailable = _MOD.RetrievalUnavailable


class TestRerankScoreValidation(unittest.TestCase):
    def test_valid_scores_succeed(self) -> None:
        result = _scores([{"index": 1, "score": 0.9}, {"index": 0, "score": 1}], count=2, top_n=2)
        self.assertEqual(result, [(1, 0.9), (0, 1.0)])

    def test_bool_score_is_rejected(self) -> None:
        with self.assertRaises(RetrievalUnavailable):
            _scores([{"index": 0, "score": True}], count=1, top_n=1)
        with self.assertRaises(RetrievalUnavailable):
            _scores([{"index": 0, "score": False}], count=1, top_n=1)

    def test_nan_score_is_rejected(self) -> None:
        with self.assertRaises(RetrievalUnavailable):
            _scores([{"index": 0, "score": math.nan}], count=1, top_n=1)

    def test_inf_score_is_rejected(self) -> None:
        with self.assertRaises(RetrievalUnavailable):
            _scores([{"index": 0, "score": math.inf}], count=1, top_n=1)
        with self.assertRaises(RetrievalUnavailable):
            _scores([{"index": 0, "score": -math.inf}], count=1, top_n=1)


if __name__ == "__main__":
    unittest.main()
