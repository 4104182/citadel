from __future__ import annotations

import gzip
import unittest
from unittest.mock import patch

from citadel import tool_outputs


class _FakeCursor:
    def __init__(self, row: tuple[bytes, ...] | None) -> None:
        self._row = row

    def fetchone(self) -> tuple[bytes, ...] | None:
        return self._row


class _FakeConn:
    def __init__(self, blob: bytes) -> None:
        self._blob = blob

    def execute(self, _sql: str, _params: tuple[object, ...]) -> _FakeCursor:
        return _FakeCursor((self._blob,))


class TestToolOutputsLimit(unittest.TestCase):
    def test_fetch_rejects_nonpositive_max_stored_bytes_before_decompressing(self) -> None:
        blob = gzip.compress(b"A" * 1024)
        conn = _FakeConn(blob)
        for bad in (-2, -1, 0, False):
            with patch.object(tool_outputs, "MAX_STORED_BYTES", bad):
                with patch.object(tool_outputs.gzip, "GzipFile", side_effect=AssertionError("must not decompress")):
                    with self.assertRaises(ValueError):
                        tool_outputs.fetch(conn, digest="abc")

    def test_fetch_returns_valid_output_within_limit(self) -> None:
        blob = gzip.compress(b"hello")
        conn = _FakeConn(blob)
        self.assertEqual(tool_outputs.fetch(conn, digest="abc"), "hello")


if __name__ == "__main__":
    unittest.main()
