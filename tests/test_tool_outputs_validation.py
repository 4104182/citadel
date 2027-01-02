"""Regression tests for input validation and corrupt body handling in tool_outputs."""

from __future__ import annotations

import gzip
import importlib.util
import pathlib
import sys
import unittest
from typing import Any

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "tool_outputs.py"
_SPEC = importlib.util.spec_from_file_location("citadel_tool_outputs_val_test", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)


class _FakeResult:
    def __init__(self, row: tuple[Any, ...] | None) -> None:
        self._row = row

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._row


class _FakeConn:
    def __init__(self, row: tuple[Any, ...] | None = None) -> None:
        self._row = row
        self.calls = 0

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> _FakeResult:
        self.calls += 1
        return _FakeResult(self._row)


class TestToolOutputsValidation(unittest.TestCase):
    def test_store_rejects_blank_or_non_string_metadata(self) -> None:
        conn = _FakeConn()
        for field_name in ("tenant_id", "run_id", "tool", "stream"):
            for bad in ("", "   ", 123):
                kwargs: dict[str, Any] = {
                    "tenant_id": "t1",
                    "run_id": "r1",
                    "tool": "read_logs",
                    "stream": "stdout",
                    "text": "ok",
                }
                kwargs[field_name] = bad
                with self.subTest(field=field_name, value=bad):
                    with self.assertRaises(ValueError):
                        _MOD.store(conn, **kwargs)
        self.assertEqual(conn.calls, 0)

    def test_store_rejects_non_string_text(self) -> None:
        conn = _FakeConn()
        with self.assertRaises(ValueError):
            _MOD.store(
                conn,
                tenant_id="t1",
                run_id="r1",
                tool="read_logs",
                stream="stdout",
                text=b"bytes",  # type: ignore[arg-type]
            )
        self.assertEqual(conn.calls, 0)

    def test_fetch_rejects_blank_or_non_string_digest(self) -> None:
        conn = _FakeConn((gzip.compress(b"hello"),))
        for bad in ("", "   ", None, 123):
            with self.subTest(digest=bad):
                with self.assertRaises(ValueError):
                    _MOD.fetch(conn, digest=bad)  # type: ignore[arg-type]
        self.assertEqual(conn.calls, 0)

    def test_fetch_rejects_none_or_corrupt_body_as_value_error(self) -> None:
        for body in (None, b"not-gzip", gzip.compress(b"\xff\xfe\xfd")):
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    _MOD.fetch(_FakeConn((body,)), digest="abc")


if __name__ == "__main__":
    unittest.main()
