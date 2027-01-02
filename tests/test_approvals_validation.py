"""Regression tests for strict field and payload validation in approvals.py."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "approvals.py"
_REF = "2f0c1e2a-0000-4000-8000-000000000001"


def _load_approvals() -> tuple[types.ModuleType, type[Exception]]:
    identity_err = type("IdentityError", (Exception,), {})
    stubs = {
        "citadel": types.ModuleType("citadel"),
        "citadel.db": types.ModuleType("citadel.db"),
        "citadel.hashing": types.ModuleType("citadel.hashing"),
        "citadel.identity": types.ModuleType("citadel.identity"),
    }
    stubs["citadel.db"].tenant_connection = None  # type: ignore[attr-defined]
    stubs["citadel.hashing"].arguments_hash = lambda args: "hash-ok"  # type: ignore[attr-defined]
    stubs["citadel.identity"].IdentityError = identity_err  # type: ignore[attr-defined]

    saved = {name: sys.modules.get(name) for name in stubs}
    try:
        sys.modules.update(stubs)
        spec = importlib.util.spec_from_file_location(
            "citadel_approvals_test_validation", _MODULE_PATH
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod, identity_err
    finally:
        for name, prev in saved.items():
            if prev is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = prev


_MOD, IdentityError = _load_approvals()
validate_approval = _MOD.validate_approval
resolve_approval = _MOD.resolve_approval


def _record(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "decision": "approved",
        "approver": "alice",
        "run_id": "run-1",
        "tool": "restart_service",
        "args_hash": "hash-ok",
        "ttl": 60,
    }
    base.update(overrides)
    return base


class TestValidateApprovalFields(unittest.TestCase):
    def test_non_mapping_record_is_rejected(self) -> None:
        for bad in (None, [], "approved", 123):
            with self.subTest(record=bad):
                with self.assertRaises(IdentityError):
                    validate_approval(
                        bad,  # type: ignore[arg-type]
                        created_at=100.0,
                        tenant_id="t1",
                        ref=_REF,
                        run_id="run-1",
                        tool="restart_service",
                        arguments={},
                        now=110.0,
                    )

    def test_whitespace_or_non_string_approver_is_rejected(self) -> None:
        for bad in ("   ", "\t\n", 123, True, ["alice"], {"id": "alice"}):
            with self.subTest(approver=bad):
                with self.assertRaises(IdentityError):
                    validate_approval(
                        _record(approver=bad),
                        created_at=100.0,
                        tenant_id="t1",
                        ref=_REF,
                        run_id="run-1",
                        tool="restart_service",
                        arguments={},
                        now=110.0,
                    )

    def test_bool_timestamps_are_rejected(self) -> None:
        for created, current in ((True, 110.0), (False, 110.0), (100.0, True), (100.0, False)):
            with self.subTest(created_at=created, now=current):
                with self.assertRaises(IdentityError):
                    validate_approval(
                        _record(),
                        created_at=created,
                        tenant_id="t1",
                        ref=_REF,
                        run_id="run-1",
                        tool="restart_service",
                        arguments={},
                        now=current,
                    )

    def test_resolve_rejects_malformed_json_payload(self) -> None:
        for raw_payload in ("{not-json", '{"decision":"approved","ttl":NaN}', "[1, 2, 3]", "null"):
            with self.subTest(payload=raw_payload):
                @contextmanager
                def fake_conn(_dsn: str, _tenant: str) -> Iterator[SimpleNamespace]:
                    yield SimpleNamespace(
                        execute=lambda *_a: SimpleNamespace(
                            fetchone=lambda p=raw_payload: (p, 100.0)
                        )
                    )

                _MOD.tenant_connection = fake_conn
                with self.assertRaises(IdentityError):
                    resolve_approval(
                        dsn="unused",
                        tenant_id="t1",
                        ref=_REF,
                        run_id="run-1",
                        tool="restart_service",
                        arguments={},
                        now=110.0,
                    )

    def test_resolve_rejects_unusable_row_timestamp(self) -> None:
        for raw_ts in (None, True, False, "not-a-number"):
            with self.subTest(ts=raw_ts):
                @contextmanager
                def fake_conn(_dsn: str, _tenant: str) -> Iterator[SimpleNamespace]:
                    yield SimpleNamespace(
                        execute=lambda *_a: SimpleNamespace(
                            fetchone=lambda t=raw_ts: (_record(), t)
                        )
                    )

                _MOD.tenant_connection = fake_conn
                with self.assertRaises(IdentityError):
                    resolve_approval(
                        dsn="unused",
                        tenant_id="t1",
                        ref=_REF,
                        run_id="run-1",
                        tool="restart_service",
                        arguments={},
                        now=110.0,
                    )


if __name__ == "__main__":
    unittest.main()
