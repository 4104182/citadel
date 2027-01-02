"""Regression tests for blank/whitespace tenant handling in scripts/audit-verify.py."""

from __future__ import annotations

import importlib.util
import io
import os
import sys
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock


def _load_audit_verify():
    path = Path(__file__).resolve().parents[1] / "scripts" / "audit-verify.py"
    spec = importlib.util.spec_from_file_location("audit_verify_tenants_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeLedger:
    def __init__(self, dsn: str) -> None:
        self.seen: list[str] = []

    def verify(self, tenant_id: str) -> tuple[bool, int]:
        self.seen.append(tenant_id)
        return True, 1

    def unaudited(self, tenant_id: str) -> list[str]:
        return []


class TestAuditVerifyTenants(unittest.TestCase):
    def test_rejects_empty_and_whitespace_tenants(self) -> None:
        mod = _load_audit_verify()
        fake_audit = types.ModuleType("citadel.audit")
        fake_audit.AuditLedger = _FakeLedger
        for argv in (["audit-verify.py", ""], ["audit-verify.py", "   "], ["audit-verify.py", "lab-a", "   "]):
            with self.subTest(argv=argv):
                called = False

                def _factory(dsn: str):
                    nonlocal called
                    called = True
                    return _FakeLedger(dsn)

                stderr = io.StringIO()
                with (
                    mock.patch.dict(sys.modules, {"citadel.audit": fake_audit}),
                    mock.patch.dict(os.environ, {"CITADEL_DB_DSN": "postgres://test"}),
                    redirect_stderr(stderr),
                ):
                    code = mod.main(argv, open_ledger=_factory)
                self.assertEqual(code, 2)
                self.assertFalse(called)

    def test_strips_valid_tenants(self) -> None:
        mod = _load_audit_verify()
        fake_audit = types.ModuleType("citadel.audit")
        fake_audit.AuditLedger = _FakeLedger
        ledger = _FakeLedger("postgres://test")
        stdout = io.StringIO()
        with (
            mock.patch.dict(sys.modules, {"citadel.audit": fake_audit}),
            mock.patch.dict(os.environ, {"CITADEL_DB_DSN": "postgres://test"}),
            redirect_stdout(stdout),
        ):
            code = mod.main(["audit-verify.py", "  lab-a  "], open_ledger=lambda _dsn: ledger)
        self.assertEqual(code, 0)
        self.assertEqual(ledger.seen, ["lab-a"])


if __name__ == "__main__":
    unittest.main()
