from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "approvals.py"


class _IdentityError(Exception):
    pass


def _load_module():
    db_stub = types.ModuleType("citadel.db")
    db_stub.tenant_connection = lambda *a, **kw: None

    hashing_stub = types.ModuleType("citadel.hashing")
    hashing_stub.arguments_hash = lambda args: "hash"

    identity_stub = types.ModuleType("citadel.identity")
    identity_stub.IdentityError = _IdentityError

    with mock.patch.dict(
        sys.modules,
        {
            "citadel.db": db_stub,
            "citadel.hashing": hashing_stub,
            "citadel.identity": identity_stub,
        },
    ):
        spec = importlib.util.spec_from_file_location("approvals_ts_test", MODULE_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(spec.name, None)
            raise
        return module


def _record():
    return {
        "decision": "approved",
        "approver": "alice",
        "run_id": "r1",
        "tool": "gh_pr",
        "args_hash": "hash",
        "ttl": 300,
    }


class TestApprovalsTimestampValidation(unittest.TestCase):
    def test_rejects_bool_created_at_and_now(self) -> None:
        mod = _load_module()
        for bad in (True, False):
            with self.subTest(created_at=bad):
                with self.assertRaises(_IdentityError):
                    mod.validate_approval(
                        _record(),
                        created_at=bad,  # type: ignore[arg-type]
                        tenant_id="t1",
                        ref="ref1",
                        run_id="r1",
                        tool="gh_pr",
                        arguments={},
                        now=100.0,
                    )
            with self.subTest(now=bad):
                with self.assertRaises(_IdentityError):
                    mod.validate_approval(
                        _record(),
                        created_at=100.0,
                        tenant_id="t1",
                        ref="ref1",
                        run_id="r1",
                        tool="gh_pr",
                        arguments={},
                        now=bad,  # type: ignore[arg-type]
                    )

    def test_accepts_valid_finite_timestamps(self) -> None:
        mod = _load_module()
        claims = mod.validate_approval(
            _record(),
            created_at=100.0,
            tenant_id="t1",
            ref="ref1",
            run_id="r1",
            tool="gh_pr",
            arguments={},
            now=200.0,
        )
        self.assertEqual(claims.approver, "alice")


if __name__ == "__main__":
    unittest.main()
