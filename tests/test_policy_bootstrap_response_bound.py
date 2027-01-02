from __future__ import annotations

import importlib.util
import json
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
        "_citadel_policy_bootstrap_test_mod",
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
            "_citadel_policy_bootstrap_test_mod", path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_policy_bootstrap_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class _FakeResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload
        self.read_args: list[int | None] = []

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, amt: int | None = None) -> bytes:
        self.read_args.append(amt)
        if amt is None:
            return self._payload
        return self._payload[:amt]


class TestPolicyBootstrapResponseBound(unittest.TestCase):
    def test_post_form_and_admin_get_and_existing_tuples_bound_reads(self) -> None:
        mod = _load_bootstrap()
        limit = mod.MAX_HTTP_RESPONSE_BYTES + 1

        r1 = _FakeResponse(json.dumps({"access_token": "tok"}).encode("utf-8"))
        mod.open_url = lambda *args, **kwargs: r1
        self.assertEqual(mod._post_form("http://kc/token", {"a": "1"}), {"access_token": "tok"})
        self.assertEqual(r1.read_args, [limit])

        r2 = _FakeResponse(json.dumps([{"id": "u1"}]).encode("utf-8"))
        mod.open_url = lambda *args, **kwargs: r2
        self.assertEqual(mod._admin_get("http://kc", "/users", "tok"), [{"id": "u1"}])
        self.assertEqual(r2.read_args, [limit])

        r3 = _FakeResponse(json.dumps({"tuples": []}).encode("utf-8"))
        mod.open_url = lambda *args, **kwargs: r3
        self.assertEqual(mod.existing_tuples("http://openfga:8080", "store-1"), set())
        self.assertEqual(r3.read_args, [limit])

    def test_rejects_oversized_response(self) -> None:
        mod = _load_bootstrap()
        oversized = b'{"x":"' + b"a" * (mod.MAX_HTTP_RESPONSE_BYTES + 1) + b'"}'

        for call in (
            lambda: mod._post_form("http://kc/token", {"a": "1"}),
            lambda: mod._admin_get("http://kc", "/users", "tok"),
            lambda: mod.existing_tuples("http://openfga:8080", "store-1"),
        ):
            resp = _FakeResponse(oversized)
            mod.open_url = lambda *args, _r=resp, **kwargs: _r
            with self.assertRaises(mod.PolicyError) as ctx:
                call()
            self.assertIn("exceeded", str(ctx.exception))
            self.assertEqual(resp.read_args, [mod.MAX_HTTP_RESPONSE_BYTES + 1])


if __name__ == "__main__":
    unittest.main()
