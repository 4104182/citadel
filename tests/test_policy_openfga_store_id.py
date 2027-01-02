from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _load_openfga(stores: list[object]) -> tuple[types.ModuleType, type[RuntimeError]]:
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
        "_citadel_policy_openfga_store_id_test_mod",
    ]
    for name in names:
        saved[name] = sys.modules.get(name)

    try:
        mod_sdk = types.ModuleType("openfga_sdk")
        mod_sdk_client = types.ModuleType("openfga_sdk.client")
        mod_sdk_models = types.ModuleType("openfga_sdk.client.models")
        mod_sdk_models.ClientCheckRequest = object
        mod_sdk_list_objects = types.ModuleType(
            "openfga_sdk.client.models.list_objects_request"
        )
        mod_sdk_list_objects.ClientListObjectsRequest = object
        mod_sdk_sync = types.ModuleType("openfga_sdk.sync")

        class _FakeClient:
            def __init__(self, cfg: object) -> None:
                self.cfg = cfg

            def list_stores(self) -> object:
                return types.SimpleNamespace(stores=stores)

        mod_sdk_sync.OpenFgaClient = _FakeClient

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
            "_citadel_policy_openfga_store_id_test_mod", path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_policy_openfga_store_id_test_mod"] = module
        spec.loader.exec_module(module)
        module.configuration = lambda api_url, store_id=None: None
        return module, policy_error
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class TestPolicyOpenFgaResolveStoreId(unittest.TestCase):
    def test_rejects_none_empty_and_whitespace_store_id(self) -> None:
        for bad_id in (None, "", "   ", 123):
            with self.subTest(bad_id=bad_id):
                stores = [types.SimpleNamespace(name="citadel", id=bad_id)]
                mod, policy_error = _load_openfga(stores)
                with self.assertRaises(policy_error):
                    mod.resolve_store_id("http://openfga:8080", "citadel")

    def test_returns_valid_string_store_id(self) -> None:
        stores = [types.SimpleNamespace(name="citadel", id="store-123")]
        mod, _ = _load_openfga(stores)
        self.assertEqual(mod.resolve_store_id("http://openfga:8080", "citadel"), "store-123")


if __name__ == "__main__":
    unittest.main()
