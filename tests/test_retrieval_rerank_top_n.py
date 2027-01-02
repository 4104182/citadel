"""Regression tests for invalid top_n in retrieval.rerank._scores()."""

from __future__ import annotations

import importlib.util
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

_SPEC = importlib.util.spec_from_file_location("citadel_retrieval_rerank_test_topn", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

_scores = _MOD._scores
RetrievalUnavailable = _MOD.RetrievalUnavailable


class TestRerankTopN(unittest.TestCase):
    def test_positive_top_n_truncates_properly(self) -> None:
        body = [{"index": 0, "score": 0.9}, {"index": 1, "score": 0.5}]
        self.assertEqual(_scores(body, count=2, top_n=1), [(0, 0.9)])

    def test_negative_top_n_is_rejected(self) -> None:
        body = [{"index": 0, "score": 0.9}, {"index": 1, "score": 0.5}]
        with self.assertRaises(ValueError):
            _scores(body, count=2, top_n=-1)

    def test_zero_top_n_is_rejected(self) -> None:
        body = [{"index": 0, "score": 0.9}]
        with self.assertRaises(ValueError):
            _scores(body, count=1, top_n=0)

    def test_bool_top_n_is_rejected(self) -> None:
        body = [{"index": 0, "score": 0.9}]
        with self.assertRaises(ValueError):
            _scores(body, count=1, top_n=True)


if __name__ == "__main__":
    unittest.main()
