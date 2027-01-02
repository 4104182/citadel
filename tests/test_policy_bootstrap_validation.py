from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
import types
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "policy" / "bootstrap.py"


def _load_bootstrap():
    openfga_sdk = types.ModuleType("openfga_sdk")
    openfga_client = types.ModuleType("openfga_sdk.client")
    openfga_models = types.ModuleType("openfga_sdk.client.models")
    openfga_sdk_models = types.ModuleType("openfga_sdk.models")
    create_store_mod = types.ModuleType("openfga_sdk.models.create_store_request")
    write_model_mod = types.ModuleType("openfga_sdk.models.write_authorization_model_request")
    sync_mod = types.ModuleType("openfga_sdk.sync")

    class ClientTuple:
        def __init__(self, user, relation, object):
            self.user = user
            self.relation = relation
            self.object = object

    openfga_models.ClientTuple = ClientTuple
    create_store_mod.CreateStoreRequest = object
    write_model_mod.WriteAuthorizationModelRequest = object
    sync_mod.OpenFgaClient = object

    citadel_pkg = types.ModuleType("citadel")
    env_mod = types.ModuleType("citadel.env")
    env_mod.secret = lambda name: "pw"
    net_mod = types.ModuleType("citadel.net")
    net_mod.open_url = lambda req, timeout=None: None

    policy_pkg = types.ModuleType("citadel.policy")

    class PolicyError(RuntimeError):
        pass

    policy_pkg.PolicyError = PolicyError
    policy_pkg.documents = types.SimpleNamespace(object_id=lambda uri: f"document:{uri}")
    policy_pkg.load_catalog = lambda: {}

    catalog_mod = types.ModuleType("citadel.policy.catalog")
    catalog_mod.ToolSpec = object

    openfga_mod = types.ModuleType("citadel.policy.openfga")
    openfga_mod.auth_headers = lambda: {}
    openfga_mod.configuration = lambda api_url, store_id=None: None
    openfga_mod.resolve_store_id = lambda api_url, name: "store-1"

    modules = {
        "openfga_sdk": openfga_sdk,
        "openfga_sdk.client": openfga_client,
        "openfga_sdk.client.models": openfga_models,
        "openfga_sdk.models": openfga_sdk_models,
        "openfga_sdk.models.create_store_request": create_store_mod,
        "openfga_sdk.models.write_authorization_model_request": write_model_mod,
        "openfga_sdk.sync": sync_mod,
        "citadel": citadel_pkg,
        "citadel.env": env_mod,
        "citadel.net": net_mod,
        "citadel.policy": policy_pkg,
        "citadel.policy.catalog": catalog_mod,
        "citadel.policy.openfga": openfga_mod,
    }
    prev = {k: sys.modules.get(k) for k in modules}
    sys.modules.update(modules)
    try:
        spec = importlib.util.spec_from_file_location("citadel.policy.bootstrap", MODULE_PATH)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel.policy.bootstrap"] = mod
        spec.loader.exec_module(mod)
        return mod, PolicyError
    finally:
        for k, v in prev.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


bootstrap, PolicyError = _load_bootstrap()


class PolicyBootstrapValidationTests(unittest.TestCase):
    def test_tuple_keys_rejects_non_dict_and_blank_fields(self) -> None:
        for bad_page in (
            None,
            [],
            {"tuples": [{"key": {"user": "", "relation": "member", "object": "tenant:a"}}]},
            {"tuples": [{"key": {"user": "user:1", "relation": "  ", "object": "tenant:a"}}]},
            {"tuples": [{"key": {"user": "user:1", "relation": "member", "object": ""}}]},
        ):
            with self.subTest(bad_page=bad_page):
                with self.assertRaises(PolicyError):
                    bootstrap.tuple_keys(bad_page)  # type: ignore[arg-type]

    def test_existing_tuples_rejects_empty_store_id(self) -> None:
        for bad in ("", "   ", None):
            with self.subTest(bad=bad):
                with self.assertRaises(PolicyError):
                    bootstrap.existing_tuples("http://openfga:8080", bad)  # type: ignore[arg-type]

    def test_existing_tuples_strips_trailing_slash(self) -> None:
        seen_urls: list[str] = []

        def fake_open(req, timeout=None):
            seen_urls.append(req.full_url)
            body = json.dumps({"tuples": [], "continuation_token": ""}).encode("utf-8")
            return nullcontext(io.BytesIO(body))

        with patch.object(bootstrap, "open_url", side_effect=fake_open):
            result = bootstrap.existing_tuples("http://openfga:8080/", "store-1")
        self.assertEqual(result, set())
        self.assertEqual(seen_urls, ["http://openfga:8080/stores/store-1/read"])

    def test_user_id_rejects_empty_username_and_strips_base_slash(self) -> None:
        with self.assertRaises(PolicyError):
            bootstrap.user_id("", "tok")
        with self.assertRaises(PolicyError):
            bootstrap.user_id(None, "tok")  # type: ignore[arg-type]

        seen_urls: list[str] = []

        def fake_open(req, timeout=None):
            seen_urls.append(req.full_url)
            body = json.dumps([{"id": "sub-1"}]).encode("utf-8")
            return nullcontext(io.BytesIO(body))

        with patch.dict(os.environ, {"KEYCLOAK_ADMIN_URL": "http://keycloak:8080/"}):
            with patch.object(bootstrap, "open_url", side_effect=fake_open):
                uid = bootstrap.user_id("alice", "tok")
        self.assertEqual(uid, "sub-1")
        self.assertTrue(seen_urls[0].startswith("http://keycloak:8080/admin/realms/"))


if __name__ == "__main__":
    unittest.main()
