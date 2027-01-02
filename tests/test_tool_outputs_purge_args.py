from __future__ import annotations

import importlib.util
import io
import os
import sys
import unittest
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "tool-outputs-purge.py"
SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _load_module():
    spec = importlib.util.spec_from_file_location("tool_outputs_purge", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _FakeResult:
    def fetchall(self):
        return [(1,), (2,)]


class _FakeConn:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[object, ...]]] = []

    def execute(self, sql: str, params: tuple[object, ...] = ()):
        self.calls.append((sql, params))
        return _FakeResult()


def _connector(conn: _FakeConn):
    @contextmanager
    def _cm(_dsn: str):
        yield conn

    return _cm


class ToolOutputsPurgeArgsTests(unittest.TestCase):
    def test_extra_positional_argument_returns_usage_without_connecting(self) -> None:
        mod = _load_module()
        conn = _FakeConn()
        stderr = io.StringIO()
        with mock.patch.dict(
            os.environ,
            {"CITADEL_OUTPUT_PURGE_DSN": "postgresql://owner@localhost/citadel"},
            clear=False,
        ), redirect_stderr(stderr):
            rc = mod.main(["tool-outputs-purge.py", "30", "extra"], connect=_connector(conn))
        self.assertEqual(rc, 2)
        self.assertEqual(conn.calls, [])
        self.assertIn("usage: tool-outputs-purge.py [DAYS]", stderr.getvalue())

    def test_whitespace_only_dsn_returns_usage_without_connecting(self) -> None:
        mod = _load_module()
        conn = _FakeConn()
        stderr = io.StringIO()
        with mock.patch.dict(
            os.environ,
            {"CITADEL_OUTPUT_PURGE_DSN": "   ", "CITADEL_DB_DSN": "\t"},
            clear=False,
        ), redirect_stderr(stderr):
            rc = mod.main(["tool-outputs-purge.py", "30"], connect=_connector(conn))
        self.assertEqual(rc, 2)
        self.assertEqual(conn.calls, [])

    def test_valid_days_and_dsn_succeeds(self) -> None:
        mod = _load_module()
        conn = _FakeConn()
        stdout = io.StringIO()
        with mock.patch.dict(
            os.environ,
            {"CITADEL_OUTPUT_PURGE_DSN": "postgresql://owner@localhost/citadel"},
            clear=False,
        ), redirect_stdout(stdout):
            rc = mod.main(["tool-outputs-purge.py", "30"], connect=_connector(conn))
        self.assertEqual(rc, 0)
        self.assertEqual(len(conn.calls), 1)
        self.assertIn("older than 30 days", stdout.getvalue())

    def test_whitespace_primary_dsn_falls_back_to_citadel_db_dsn(self) -> None:
        mod = _load_module()
        seen_dsns: list[str] = []
        conn = _FakeConn()

        @contextmanager
        def _cm(dsn: str):
            seen_dsns.append(dsn)
            yield conn

        with mock.patch.dict(
            os.environ,
            {
                "CITADEL_OUTPUT_PURGE_DSN": "   ",
                "CITADEL_DB_DSN": "  postgresql://fallback@localhost/citadel  ",
            },
            clear=False,
        ), redirect_stdout(io.StringIO()):
            rc = mod.main(["tool-outputs-purge.py"], connect=_cm)
        self.assertEqual(rc, 0)
        self.assertEqual(seen_dsns, ["postgresql://fallback@localhost/citadel"])


if __name__ == "__main__":
    unittest.main()
