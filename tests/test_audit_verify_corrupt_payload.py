from __future__ import annotations

import importlib
import sys
import types
import unittest
from contextlib import contextmanager
from typing import Any


def _install_db_stub() -> None:
    if "citadel.db" in sys.modules:
        return
    try:
        import psycopg  # noqa: F401
        return
    except ModuleNotFoundError:
        pass
    db = types.ModuleType("citadel.db")

    @contextmanager
    def _tenant_connection(_dsn: str, _tenant_id: str) -> Any:
        yield None

    db.tenant_connection = _tenant_connection  # type: ignore[attr-defined]
    sys.modules["citadel.db"] = db


_install_db_stub()
audit = importlib.import_module("citadel.audit")


class _FakeResult:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows

    def fetchall(self) -> list[tuple[Any, ...]]:
        return self._rows


class _FakeConn:
    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows

    def execute(self, _sql: str, _params: tuple[Any, ...]) -> _FakeResult:
        return _FakeResult(self._rows)


class TestAuditVerifyCorruptPayload(unittest.TestCase):
    def _verify_rows(self, rows: list[tuple[Any, ...]]) -> tuple[bool, int]:
        orig = audit.tenant_connection

        @contextmanager
        def _fake(_dsn: str, _tenant_id: str) -> Any:
            yield _FakeConn(rows)

        audit.tenant_connection = _fake
        try:
            return audit.AuditLedger("fake://dsn").verify("tenant-a")
        finally:
            audit.tenant_connection = orig

    def test_non_string_payload_returns_false(self) -> None:
        for bad_payload in (None, 123, ["a"]):
            rows = [(1, "tool.call", "agent", "a1", bad_payload, audit.GENESIS, "deadbeef")]
            self.assertEqual(self._verify_rows(rows), (False, 1))

    def test_dict_with_nonfinite_float_returns_false(self) -> None:
        rows = [(1, "tool.call", "agent", "a1", {"x": float("nan")}, audit.GENESIS, "deadbeef")]
        self.assertEqual(self._verify_rows(rows), (False, 1))

    def test_valid_chain_passes(self) -> None:
        body = audit.canonical({"ok": True})
        digest = audit.event_hash(
            prev_hash=audit.GENESIS,
            tenant_id="tenant-a",
            seq=1,
            event_type="tool.call",
            actor_type="agent",
            actor_id="a1",
            body=body,
        )
        rows = [(1, "tool.call", "agent", "a1", body, audit.GENESIS, digest)]
        self.assertEqual(self._verify_rows(rows), (True, 1))


if __name__ == "__main__":
    unittest.main()
