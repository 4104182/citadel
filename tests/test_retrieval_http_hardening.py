"""Regression tests for HTTPError stream closing and bounded reads in retrieval."""

from __future__ import annotations

import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from citadel.retrieval import embed, rerank  # noqa: E402
from citadel.retrieval.errors import RetrievalUnavailable  # noqa: E402


class _TrackingResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload
        self.read_sizes: list[int | None] = []

    def __enter__(self) -> _TrackingResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, size: int | None = -1) -> bytes:
        self.read_sizes.append(size)
        if size is None or size < 0:
            return self._payload
        return self._payload[:size]


class _TrackingHTTPError(HTTPError):
    def __init__(self, url: str, code: int) -> None:
        super().__init__(url, code, "error", {}, io.BytesIO(b"fail"))
        self.closed = False

    def close(self) -> None:
        self.closed = True
        super().close()


class RetrievalHttpHardeningTests(unittest.TestCase):
    def test_embed_closes_http_error_stream(self) -> None:
        err = _TrackingHTTPError("https://embed.test/v1/embeddings", 502)
        embedder = embed.OmniRouteEmbedder(
            base_url="https://embed.test",
            api_key="test-key",
            model="test-model",
        )
        with mock.patch.object(embed.net, "open_url", side_effect=err):
            with self.assertRaises(RetrievalUnavailable):
                embedder.embed(["hello"])
        self.assertTrue(err.closed)

    def test_embed_rejects_oversized_response_with_bounded_read(self) -> None:
        resp = _TrackingResponse(b"x" * (embed.MAX_RESPONSE_BYTES + 10))
        embedder = embed.OmniRouteEmbedder(
            base_url="https://embed.test",
            api_key="test-key",
            model="test-model",
        )
        with mock.patch.object(embed.net, "open_url", return_value=resp):
            with self.assertRaises(RetrievalUnavailable):
                embedder.embed(["hello"])
        self.assertEqual(resp.read_sizes, [embed.MAX_RESPONSE_BYTES + 1])

    def test_embed_accepts_valid_response_and_rejects_bool_index(self) -> None:
        valid = json.dumps({"data": [{"index": 0, "embedding": [0.1, 0.2]}]}, allow_nan=False).encode()
        embedder = embed.OmniRouteEmbedder(
            base_url="https://embed.test",
            api_key="test-key",
            model="test-model",
        )
        with mock.patch.object(embed.net, "open_url", return_value=_TrackingResponse(valid)):
            self.assertEqual(embedder.embed(["hello"]), [[0.1, 0.2]])
        bad = json.dumps({"data": [{"index": True, "embedding": [0.1, 0.2]}]}, allow_nan=False).encode()
        with mock.patch.object(embed.net, "open_url", return_value=_TrackingResponse(bad)):
            with self.assertRaises(RetrievalUnavailable):
                embedder.embed(["hello"])

    def test_rerank_closes_http_error_stream(self) -> None:
        err = _TrackingHTTPError("https://rerank.test/rerank", 503)
        client = rerank.TeiReranker("https://rerank.test")
        with mock.patch.object(rerank.net, "open_url", side_effect=err):
            with self.assertRaises(RetrievalUnavailable):
                client.rerank("q", ["doc"], top_n=1)
        self.assertTrue(err.closed)

    def test_rerank_rejects_oversized_response_with_bounded_read(self) -> None:
        resp = _TrackingResponse(b"x" * (rerank.MAX_RESPONSE_BYTES + 10))
        client = rerank.TeiReranker("https://rerank.test")
        with mock.patch.object(rerank.net, "open_url", return_value=resp):
            with self.assertRaises(RetrievalUnavailable):
                client.rerank("q", ["doc"], top_n=1)
        self.assertEqual(resp.read_sizes, [rerank.MAX_RESPONSE_BYTES + 1])

    def test_rerank_accepts_valid_response_within_limit(self) -> None:
        valid = json.dumps([{"index": 0, "score": 0.9}], allow_nan=False).encode()
        client = rerank.TeiReranker("https://rerank.test")
        with mock.patch.object(rerank.net, "open_url", return_value=_TrackingResponse(valid)):
            self.assertEqual(client.rerank("q", ["doc"], top_n=1), [(0, 0.9)])


if __name__ == "__main__":
    unittest.main()
