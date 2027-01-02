"""Regression tests bounding response.read() in TeiReranker.rerank()."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import types
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = _REPO_ROOT / "src" / "citadel" / "retrieval" / "rerank.py"


def _load_rerank():
    pkg_citadel = types.ModuleType("citadel")
    mod_net = types.ModuleType("citadel.net")
    mod_net.open_url = lambda request, timeout=30, opener=None: opener(request, timeout=timeout)
    pkg_retrieval = types.ModuleType("citadel.retrieval")
    mod_errors = types.ModuleType("citadel.retrieval.errors")
    mod_errors.RetrievalUnavailable = type("RetrievalUnavailable", (RuntimeError,), {})

    pkg_citadel.net = mod_net
    sys.modules["citadel"] = pkg_citadel
    sys.modules["citadel.net"] = mod_net
    sys.modules["citadel.retrieval"] = pkg_retrieval
    sys.modules["citadel.retrieval.errors"] = mod_errors

    spec = importlib.util.spec_from_file_location("citadel_retrieval_rerank_bound_test", _MODULE_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


rerank_mod = _load_rerank()


class _RecordingResponse(io.BytesIO):
    def __init__(self, data: bytes) -> None:
        super().__init__(data)
        self.read_sizes: list[int | None] = []

    def __enter__(self) -> _RecordingResponse:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def read(self, size: int | None = -1) -> bytes:
        self.read_sizes.append(size)
        return super().read(size)


class TestRerankResponseBound(unittest.TestCase):
    def test_rerank_uses_bounded_read(self) -> None:
        payload = json.dumps([{"index": 0, "score": 0.9}]).encode()
        resp = _RecordingResponse(payload)
        client = rerank_mod.TeiReranker(
            "http://reranker",
            opener=lambda req, timeout=30: resp,
        )
        ranked = client.rerank("query", ["doc"], top_n=1)
        self.assertEqual(ranked, [(0, 0.9)])
        self.assertEqual(resp.read_sizes, [rerank_mod.MAX_RESPONSE_BYTES + 1])

    def test_rerank_rejects_oversized_response(self) -> None:
        oversized = b" " * (rerank_mod.MAX_RESPONSE_BYTES + 1)
        resp = _RecordingResponse(oversized)
        client = rerank_mod.TeiReranker(
            "http://reranker",
            opener=lambda req, timeout=30: resp,
        )
        with self.assertRaises(rerank_mod.RetrievalUnavailable):
            client.rerank("query", ["doc"], top_n=1)


if __name__ == "__main__":
    unittest.main()
