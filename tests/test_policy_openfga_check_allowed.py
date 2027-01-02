from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _load_openfga(response: object) -> tuple[types.ModuleType, type[RuntimeError]]:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "policy" / "openfga.py"

    saved: dict[str, types.ModuleType | None] = {}
    names = [
        "openfga_sdk",
        "openfga_sdk.client",
        "openfga_sdk.client.models",
        "openfga_sdk.client.models.list_objects_request",
        "openfga_sdk.sync",
        "citadel",
        "citadel.env",
        "citadel.policy",
        "citadel.policy.authorize",
        "_citadel_policy_openfga_allowed_test_mod",
    ]
    for name in names:
        saved[name] = sys.modules.get(name)

    try:
        mod_sdk = types.ModuleType("openfga_sdk")
        mod_sdk_client = types.ModuleType("openfga_sdk.client")
        mod_sdk_models = types.ModuleType("openfga_sdk.client.models")

        class _CheckReq:
            def __init__(self, **kwargs: object) -> None:
                self.kwargs = kwargs

        mod_sdk_models.ClientCheckRequest = _CheckReq
        mod_sdk_list_objects = types.ModuleType(
            "openfga_sdk.client.models.list_objects_request"
        )
        mod_sdk_list_objects.ClientListObjectsRequest = object
        mod_sdk_sync = types.ModuleType("openfga_sdk.sync")
        mod_sdk_sync.OpenFgaClient = object

        pkg_citadel = types.ModuleType("citadel")
        mod_env = types.ModuleType("citadel.env")
        mod_env.bearer_header = lambda env_name: {}

        policy_error = type("PolicyError", (RuntimeError,), {})
        pkg_policy = types.ModuleType("citadel.policy")
        pkg_policy.PolicyError = policy_error
        pkg_policy.documents = types.ModuleType("citadel.policy.documents")
        mod_auth = types.ModuleType("citadel.policy.authorize")
        mod_auth.POLICY_USER_PREFIX = "user:"

        sys.modules["openfga_sdk"] = mod_sdk
        sys.modules["openfga_sdk.client"] = mod_sdk_client
        sys.modules["openfga_sdk.client.models"] = mod_sdk_models
        sys.modules["openfga_sdk.client.models.list_objects_request"] = mod_sdk_list_objects
        sys.modules["openfga_sdk.sync"] = mod_sdk_sync
        sys.modules["citadel"] = pkg_citadel
        sys.modules["citadel.env"] = mod_env
        sys.modules["citadel.policy"] = pkg_policy
        sys.modules["citadel.policy.authorize"] = mod_auth

        spec = importlib.util.spec_from_file_location(
            "_citadel_policy_openfga_allowed_test_mod", path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_policy_openfga_allowed_test_mod"] = module
        spec.loader.exec_module(module)
        return module, policy_error
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class _FakeClient:
    def __init__(self, response: object) -> None:
        self._response = response

    def check(self, req: object) -> object:
        return self._response


class TestPolicyOpenFgaCheckAllowed(unittest.TestCase):
    def test_rejects_non_bool_allowed_value(self) -> None:
        for bad in ("false", "true", 1, 0, None, {"allowed": False}):
            with self.subTest(bad=bad):
                resp = types.SimpleNamespace(allowed=bad)
                mod, policy_error = _load_openfga(resp)
                checker = mod.OpenFgaChecker(_FakeClient(resp))
                with self.assertRaises(policy_error):
                    checker.can_call(user="user:alice", obj="tool:lab-a/foo")

    def test_accepts_bool_allowed_values(self) -> None:
        for value in (True, False):
            with self.subTest(value=value):
                resp = types.SimpleNamespace(allowed=value)
                mod, _ = _load_openfga(resp)
                checker = mod.OpenFgaChecker(_FakeClient(resp))
                self.assertIs(checker.can_call(user="user:alice", obj="tool:lab-a/foo"), value)


if __name__ == "__main__":
    unittest.main()
