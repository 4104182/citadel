"""Regression tests for non-finite timestamps in validate_approval()."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "approvals.py"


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
        spec = importlib.util.spec_from_file_location("citadel_approvals_test_nonfinite", _MODULE_PATH)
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

_RECORD = {
    "decision": "approved",
    "approver": "alice",
    "run_id": "run-1",
    "tool": "git_push",
    "args_hash": "hash-ok",
    "ttl": 60,
}


class TestValidateApprovalNonFiniteTime(unittest.TestCase):
    def test_finite_valid_approval_accepted(self) -> None:
        claims = validate_approval(
            _RECORD,
            created_at=100.0,
            tenant_id="t1",
            ref="ref-1",
            run_id="run-1",
            tool="git_push",
            arguments={},
            now=130.0,
        )
        self.assertEqual(claims.approver, "alice")

    def test_nan_created_at_is_rejected(self) -> None:
        with self.assertRaises(IdentityError):
            validate_approval(
                _RECORD,
                created_at=float("nan"),
                tenant_id="t1",
                ref="ref-1",
                run_id="run-1",
                tool="git_push",
                arguments={},
                now=130.0,
            )

    def test_nan_now_is_rejected(self) -> None:
        with self.assertRaises(IdentityError):
            validate_approval(
                _RECORD,
                created_at=100.0,
                tenant_id="t1",
                ref="ref-1",
                run_id="run-1",
                tool="git_push",
                arguments={},
                now=float("nan"),
            )

    def test_inf_timestamps_are_rejected(self) -> None:
        for created, current in (
            (float("inf"), 130.0),
            (float("-inf"), 130.0),
            (100.0, float("inf")),
            (100.0, float("-inf")),
        ):
            with self.subTest(created_at=created, now=current):
                with self.assertRaises(IdentityError):
                    validate_approval(
                        _RECORD,
                        created_at=created,
                        tenant_id="t1",
                        ref="ref-1",
                        run_id="run-1",
                        tool="git_push",
                        arguments={},
                        now=current,
                    )


if __name__ == "__main__":
    unittest.main()
