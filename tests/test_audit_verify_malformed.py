from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Any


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


def _load_audit(rows: list[tuple[Any, ...]]) -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "audit.py"
    saved: dict[str, types.ModuleType | None] = {}
    names = ["citadel", "citadel.db", "_citadel_audit_malformed_test_mod"]
    for name in names:
        saved[name] = sys.modules.get(name)
    try:
        pkg = types.ModuleType("citadel")
        db_mod = types.ModuleType("citadel.db")

        @contextmanager
        def _tenant_connection(_dsn: str, _tenant_id: str):
            yield _FakeConn(rows)

        db_mod.tenant_connection = _tenant_connection
        sys.modules["citadel"] = pkg
        sys.modules["citadel.db"] = db_mod

        spec = importlib.util.spec_from_file_location("_citadel_audit_malformed_test_mod", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_audit_malformed_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class TestAuditVerifyMalformedRows(unittest.TestCase):
    def test_valid_single_event_verifies_true(self) -> None:
        mod = _load_audit([])
        body = mod.canonical({"ok": True})
        digest = mod.event_hash(
            prev_hash=mod.GENESIS,
            tenant_id="t1",
            seq=1,
            event_type="run.start",
            actor_type="user",
            actor_id="u1",
            body=body,
        )
        mod = _load_audit([(1, "run.start", "user", "u1", {"ok": True}, mod.GENESIS, digest)])
        ok, count = mod.AuditLedger("dsn").verify("t1")
        self.assertEqual((ok, count), (True, 1))

    def test_none_payload_returns_false_instead_of_type_error(self) -> None:
        mod = _load_audit([(1, "run.start", "user", "u1", None, "0" * 64, "0" * 64)])
        self.assertEqual(mod.AuditLedger("dsn").verify("t1"), (False, 1))

    def test_non_object_json_payload_returns_false(self) -> None:
        mod = _load_audit([])
        body = mod.canonical([1, 2, 3])
        digest = mod.event_hash(
            prev_hash=mod.GENESIS,
            tenant_id="t1",
            seq=1,
            event_type="run.start",
            actor_type="user",
            actor_id="u1",
            body=body,
        )
        mod = _load_audit([(1, "run.start", "user", "u1", "[1,2,3]", mod.GENESIS, digest)])
        self.assertEqual(mod.AuditLedger("dsn").verify("t1"), (False, 1))

    def test_malformed_seq_returns_false_instead_of_crashing(self) -> None:
        for bad_seq in (None, "abc", True):
            with self.subTest(bad_seq=bad_seq):
                mod = _load_audit([(bad_seq, "run.start", "user", "u1", {}, "0" * 64, "0" * 64)])
                self.assertEqual(mod.AuditLedger("dsn").verify("t1"), (False, 1))


if __name__ == "__main__":
    unittest.main()
