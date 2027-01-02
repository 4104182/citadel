from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "policy" / "authorize.py"


def _load_authorize():
    denials: list[str] = []

    citadel_pkg = types.ModuleType("citadel")
    metrics_mod = types.ModuleType("citadel.metrics")
    metrics_mod.policy_denial = denials.append
    citadel_pkg.metrics = metrics_mod

    policy_pkg = types.ModuleType("citadel.policy")
    catalog_mod = types.ModuleType("citadel.policy.catalog")

    @dataclass(frozen=True)
    class ToolSpec:
        name: str
        tier: str
        agent: str

    catalog_mod.ToolSpec = ToolSpec
    catalog_mod.load_catalog = lambda: {}

    prev = {
        k: sys.modules.get(k)
        for k in ("citadel", "citadel.metrics", "citadel.policy", "citadel.policy.catalog")
    }
    sys.modules["citadel"] = citadel_pkg
    sys.modules["citadel.metrics"] = metrics_mod
    sys.modules["citadel.policy"] = policy_pkg
    sys.modules["citadel.policy.catalog"] = catalog_mod
    try:
        spec = importlib.util.spec_from_file_location("citadel.policy.authorize", MODULE_PATH)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel.policy.authorize"] = mod
        spec.loader.exec_module(mod)
        return mod, ToolSpec, denials
    finally:
        for k, v in prev.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


auth, ToolSpec, DENIALS = _load_authorize()


class _Checker:
    def __init__(self, allow_call: bool = True, allow_approve: bool = True) -> None:
        self.allow_call = allow_call
        self.allow_approve = allow_approve
        self.calls: list[tuple[str, str, str]] = []

    def can_call(self, *, user: str, obj: str) -> bool:
        self.calls.append(("can_call", user, obj))
        return self.allow_call

    def can_approve(self, *, agent: str, obj: str) -> bool:
        self.calls.append(("can_approve", agent, obj))
        return self.allow_approve

    def readable_documents(self, *, user: str) -> list[str]:
        return []


class _RunStore:
    def __init__(self, valid: bool = True) -> None:
        self.valid = valid
        self.calls: list[tuple[str, str]] = []

    def exists(self, *, tenant_id: str, run_id: str) -> bool:
        self.calls.append((tenant_id, run_id))
        return self.valid


class AuthorizeValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        DENIALS.clear()
        self.catalog = {
            "read_logs": ToolSpec(name="read_logs", tier="T0", agent="ops"),
            "deploy": ToolSpec(name="deploy", tier="T1", agent="ops"),
        }

    def test_valid_object_ids(self) -> None:
        self.assertEqual(auth.tool_object("tenant-a", "read_logs"), "tool:tenant-a/read_logs")
        self.assertEqual(auth.agent_object("tenant-a", "ops"), "agent:tenant-a/ops")

    def test_tool_object_rejects_bad_ids(self) -> None:
        for tenant, tool in [
            ("", "read_logs"),
            ("   ", "read_logs"),
            ("t1:extra", "read_logs"),
            ("t1/other", "read_logs"),
            ("t1\n", "read_logs"),
            ("t1", "read:logs"),
            ("t1", "read/logs"),
            (None, "read_logs"),
            ("t1", 123),
        ]:
            with self.subTest(tenant=tenant, tool=tool):
                with self.assertRaises(ValueError):
                    auth.tool_object(tenant, tool)  # type: ignore[arg-type]

    def test_agent_object_rejects_bad_ids(self) -> None:
        for tenant, agent in [
            ("", "ops"),
            ("t1:x", "ops"),
            ("t1/x", "ops"),
            ("t1", "ops:admin"),
            ("t1", "ops/admin"),
            ("t1", " "),
            (123, "ops"),
            ("t1", None),
        ]:
            with self.subTest(tenant=tenant, agent=agent):
                with self.assertRaises(ValueError):
                    auth.agent_object(tenant, agent)  # type: ignore[arg-type]

    def test_authorize_denies_non_string_identity_fields(self) -> None:
        checker = _Checker()
        store = _RunStore()
        for field_name in ("tenant_id", "user_id", "run_id", "agent_id"):
            kwargs = dict(
                user_id="alice",
                tenant_id="tenant-a",
                run_id="run-1",
                agent_id="ops",
                tool="read_logs",
            )
            kwargs[field_name] = None  # type: ignore[assignment]
            with self.subTest(field=field_name):
                dec = auth.authorize(auth.AuthorizationRequest(**kwargs), checker, store, self.catalog)
                self.assertEqual(dec.outcome, "deny")
        self.assertEqual(checker.calls, [])
        self.assertEqual(store.calls, [])

    def test_authorize_denies_delimiter_injection_before_store_and_checker(self) -> None:
        checker = _Checker()
        store = _RunStore()
        for tenant in ("t1/other", "t1:other", "t1\nbad"):
            with self.subTest(tenant=tenant):
                req = auth.AuthorizationRequest(
                    user_id="alice",
                    tenant_id=tenant,
                    run_id="run-1",
                    agent_id="ops",
                    tool="read_logs",
                )
                dec = auth.authorize(req, checker, store, self.catalog)
                self.assertEqual(dec.outcome, "deny")
                self.assertEqual(dec.rule_id, "identity.invalid_id")
        self.assertEqual(checker.calls, [])
        self.assertEqual(store.calls, [])

    def test_authorize_valid_t0_and_t1_still_work(self) -> None:
        checker = _Checker()
        store = _RunStore()
        dec0 = auth.authorize(
            auth.AuthorizationRequest("alice", "tenant-a", "run-1", "ops", "read_logs"),
            checker,
            store,
            self.catalog,
        )
        self.assertEqual(dec0.outcome, "allow")
        dec1 = auth.authorize(
            auth.AuthorizationRequest("alice", "tenant-a", "run-1", "ops", "deploy"),
            checker,
            store,
            self.catalog,
        )
        self.assertEqual(dec1.outcome, "requires_approval")

    def test_authorize_approval_denies_non_string_identity_fields(self) -> None:
        checker = _Checker()
        for field_name in (
            "tenant_id",
            "approving_agent",
            "origin_agent",
            "approving_user",
            "origin_user",
        ):
            kwargs = dict(
                tenant_id="tenant-a",
                approving_agent="reviewer",
                origin_agent="ops",
                approving_user="bob",
                origin_user="alice",
                tool="deploy",
            )
            kwargs[field_name] = 42  # type: ignore[assignment]
            with self.subTest(field=field_name):
                dec = auth.authorize_approval(auth.ApprovalAuthorization(**kwargs), checker, self.catalog)
                self.assertEqual(dec.outcome, "deny")
        self.assertEqual(checker.calls, [])

    def test_authorize_approval_denies_delimiter_injection_before_checker(self) -> None:
        checker = _Checker()
        for tenant, agent in [("t1/other", "reviewer"), ("t1:other", "reviewer"), ("t1", "rev/bad"), ("t1", "rev:bad")]:
            with self.subTest(tenant=tenant, agent=agent):
                req = auth.ApprovalAuthorization(
                    tenant_id=tenant,
                    approving_agent=agent,
                    origin_agent="ops",
                    approving_user="bob",
                    origin_user="alice",
                    tool="deploy",
                )
                dec = auth.authorize_approval(req, checker, self.catalog)
                self.assertEqual(dec.outcome, "deny")
                self.assertEqual(dec.rule_id, "identity.invalid_id")
        self.assertEqual(checker.calls, [])

    def test_authorize_approval_valid_still_works(self) -> None:
        checker = _Checker()
        req = auth.ApprovalAuthorization(
            tenant_id="tenant-a",
            approving_agent="reviewer",
            origin_agent="ops",
            approving_user="bob",
            origin_user="alice",
            tool="deploy",
        )
        dec = auth.authorize_approval(req, checker, self.catalog)
        self.assertEqual(dec.outcome, "allow")


if __name__ == "__main__":
    unittest.main()
