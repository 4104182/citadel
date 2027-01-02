"""Regression tests for bounded gzip decompression in tool_outputs.fetch()."""

from __future__ import annotations

import gzip
import importlib.util
import pathlib
import sys
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "tool_outputs.py"
_SPEC = importlib.util.spec_from_file_location("citadel_tool_outputs_test_fetch", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

fetch = _MOD.fetch


class _FakeResult:
    def __init__(self, row: tuple[bytes] | None) -> None:
        self._row = row

    def fetchone(self) -> tuple[bytes] | None:
        return self._row


class _FakeConn:
    def __init__(self, body: bytes | None) -> None:
        self._body = body

    def execute(self, sql: str, params: tuple[object, ...]) -> _FakeResult:
        return _FakeResult(None if self._body is None else (self._body,))


class TestToolOutputsFetchBound(unittest.TestCase):
    def test_fetch_returns_decompressed_text_within_limit(self) -> None:
        payload = gzip.compress(b"hello citadel")
        self.assertEqual(fetch(_FakeConn(payload), digest="abc"), "hello citadel")

    def test_fetch_returns_none_when_missing(self) -> None:
        self.assertIsNone(fetch(_FakeConn(None), digest="missing"))

    def test_fetch_rejects_oversized_decompressed_body(self) -> None:
        bomb = gzip.compress(b"a" * (_MOD.MAX_STORED_BYTES + 1))
        with self.assertRaises(ValueError):
            fetch(_FakeConn(bomb), digest="bomb")


if __name__ == "__main__":
    unittest.main()
