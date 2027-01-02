from __future__ import annotations

import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path


def _load_bootstrap() -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "policy" / "bootstrap.py"

    saved: dict[str, types.ModuleType | None] = {}
    names = [
        "openfga_sdk",
        "openfga_sdk.client",
        "openfga_sdk.client.models",
        "openfga_sdk.models",
        "openfga_sdk.models.create_store_request",
        "openfga_sdk.models.write_authorization_model_request",
        "openfga_sdk.sync",
        "citadel",
        "citadel.env",
        "citadel.net",
        "citadel.policy",
        "citadel.policy.catalog",
        "citadel.policy.openfga",
        "_citadel_policy_bootstrap_uq_test_mod",
    ]
    for name in names:
        saved[name] = sys.modules.get(name)

    try:
        mod_sdk = types.ModuleType("openfga_sdk")
        mod_sdk_client = types.ModuleType("openfga_sdk.client")
        mod_sdk_models = types.ModuleType("openfga_sdk.client.models")
        mod_sdk_models.ClientTuple = object
        mod_sdk_req = types.ModuleType("openfga_sdk.models")
        mod_create_store = types.ModuleType("openfga_sdk.models.create_store_request")
        mod_create_store.CreateStoreRequest = object
        mod_write_model = types.ModuleType(
            "openfga_sdk.models.write_authorization_model_request"
        )
        mod_write_model.WriteAuthorizationModelRequest = object
        mod_sdk_sync = types.ModuleType("openfga_sdk.sync")
        mod_sdk_sync.OpenFgaClient = object

        pkg_citadel = types.ModuleType("citadel")
        mod_env = types.ModuleType("citadel.env")
        mod_env.secret = lambda name: "secret"
        mod_net = types.ModuleType("citadel.net")
        mod_net.open_url = lambda *args, **kwargs: None

        pkg_policy = types.ModuleType("citadel.policy")
        pkg_policy.PolicyError = type("PolicyError", (RuntimeError,), {})
        pkg_policy.documents = types.ModuleType("citadel.policy.documents")
        pkg_policy.load_catalog = lambda: []
        mod_catalog = types.ModuleType("citadel.policy.catalog")
        mod_catalog.ToolSpec = object
        mod_openfga = types.ModuleType("citadel.policy.openfga")
        mod_openfga.auth_headers = lambda: {}
        mod_openfga.configuration = lambda api_url: None
        mod_openfga.resolve_store_id = lambda api_url, store_name: "store-1"

        sys.modules["openfga_sdk"] = mod_sdk
        sys.modules["openfga_sdk.client"] = mod_sdk_client
        sys.modules["openfga_sdk.client.models"] = mod_sdk_models
        sys.modules["openfga_sdk.models"] = mod_sdk_req
        sys.modules["openfga_sdk.models.create_store_request"] = mod_create_store
        sys.modules[
            "openfga_sdk.models.write_authorization_model_request"
        ] = mod_write_model
        sys.modules["openfga_sdk.sync"] = mod_sdk_sync
        sys.modules["citadel"] = pkg_citadel
        sys.modules["citadel.env"] = mod_env
        sys.modules["citadel.net"] = mod_net
        sys.modules["citadel.policy"] = pkg_policy
        sys.modules["citadel.policy.catalog"] = mod_catalog
        sys.modules["citadel.policy.openfga"] = mod_openfga

        spec = importlib.util.spec_from_file_location(
            "_citadel_policy_bootstrap_uq_test_mod", path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_policy_bootstrap_uq_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class TestPolicyBootstrapUserQuery(unittest.TestCase):
    def setUp(self) -> None:
        self._old_realm = os.environ.get("KEYCLOAK_REALM")

    def tearDown(self) -> None:
        if self._old_realm is None:
            os.environ.pop("KEYCLOAK_REALM", None)
        else:
            os.environ["KEYCLOAK_REALM"] = self._old_realm

    def test_percent_encodes_realm_and_username(self) -> None:
        mod = _load_bootstrap()
        os.environ["KEYCLOAK_REALM"] = "my/realm?x=1"
        seen: list[str] = []

        def fake_get(base: str, path: str, token: str) -> list[dict[str, str]]:
            seen.append(path)
            return [{"id": "sub-1"}]

        mod._admin_get = fake_get
        self.assertEqual(mod.user_id("alice&exact=false#frag", "tok"), "sub-1")
        self.assertEqual(
            seen,
            ["/admin/realms/my%2Frealm%3Fx%3D1/users?username=alice%26exact%3Dfalse%23frag&exact=true"],
        )


if __name__ == "__main__":
    unittest.main()
