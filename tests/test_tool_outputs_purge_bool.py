"""Regression tests for bool and non-int retention periods in tool_outputs.purge()."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "tool_outputs.py"
_SPEC = importlib.util.spec_from_file_location("citadel_tool_outputs_test_bool", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

purge = _MOD.purge


class _FakeResult:
    def fetchall(self) -> list[tuple[str]]:
        return [("d1",)]


class _FakeConn:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[object, ...]]] = []

    def execute(self, sql: str, params: tuple[object, ...]) -> _FakeResult:
        self.calls.append((sql, params))
        return _FakeResult()


class TestToolOutputsPurgeValidation(unittest.TestCase):
    def test_positive_int_days_is_accepted(self) -> None:
        conn = _FakeConn()
        self.assertEqual(purge(conn, days=30), 1)
        self.assertEqual(len(conn.calls), 1)
        self.assertEqual(conn.calls[0][1], (30,))

    def test_bool_true_is_rejected(self) -> None:
        conn = _FakeConn()
        with self.assertRaises(ValueError):
            purge(conn, days=True)
        self.assertEqual(conn.calls, [])

    def test_bool_false_is_rejected(self) -> None:
        conn = _FakeConn()
        with self.assertRaises(ValueError):
            purge(conn, days=False)
        self.assertEqual(conn.calls, [])

    def test_non_int_and_non_positive_are_rejected(self) -> None:
        for bad in (0, -7, 0.5, 30.0):
            with self.subTest(days=bad):
                conn = _FakeConn()
                with self.assertRaises(ValueError):
                    purge(conn, days=bad)  # type: ignore[arg-type]
                self.assertEqual(conn.calls, [])


if __name__ == "__main__":
    unittest.main()
