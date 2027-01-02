"""Regression tests for bounded HTTP reads and pagination guards in policy helpers."""
from __future__ import annotations

import importlib.util
import io
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


class _FakePolicyError(RuntimeError):
    pass


class _FakeResponse(io.BytesIO):
    def __init__(self, payload: bytes) -> None:
        super().__init__(payload)
        self.read_sizes: list[int | None] = []

    def read(self, size: int | None = -1) -> bytes:
        self.read_sizes.append(size)
        return super().read(size)

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


def _load_module(name: str, rel_path: str, extra_modules: dict[str, types.ModuleType]):
    with patch.dict(sys.modules, extra_modules):
        spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod


def _base_stubs() -> dict[str, types.ModuleType]:
    policy_pkg = types.ModuleType("citadel.policy")
    policy_pkg.__path__ = [str(SRC / "citadel" / "policy")]
    policy_pkg.PolicyError = _FakePolicyError
    policy_pkg.documents = types.SimpleNamespace(document_tuples=lambda *_a, **_k: [])
    policy_pkg.load_catalog = lambda *_a, **_k: ()

    catalog_mod = types.ModuleType("citadel.policy.catalog")
    catalog_mod.ToolSpec = object

    openfga_helper = types.ModuleType("citadel.policy.openfga")
    openfga_helper.TOKEN_ENV = "OPENFGA_TOKEN"
    openfga_helper.auth_headers = lambda: {}
    openfga_helper.configuration = lambda url: {"url": url}
    openfga_helper.resolve_store_id = lambda *_a, **_k: "store1"

    sdk = types.ModuleType("openfga_sdk")
    client = types.ModuleType("openfga_sdk.client")
    client_models = types.ModuleType("openfga_sdk.client.models")
    client_models.ClientTuple = object
    models = types.ModuleType("openfga_sdk.models")
    csr = types.ModuleType("openfga_sdk.models.create_store_request")
    csr.CreateStoreRequest = object
    wamr = types.ModuleType("openfga_sdk.models.write_authorization_model_request")
    wamr.WriteAuthorizationModelRequest = object
    sync_mod = types.ModuleType("openfga_sdk.sync")
    sync_mod.OpenFgaClient = object

    return {
        "citadel.policy": policy_pkg,
        "citadel.policy.catalog": catalog_mod,
        "citadel.policy.openfga": openfga_helper,
        "openfga_sdk": sdk,
        "openfga_sdk.client": client,
        "openfga_sdk.client.models": client_models,
        "openfga_sdk.models": models,
        "openfga_sdk.models.create_store_request": csr,
        "openfga_sdk.models.write_authorization_model_request": wamr,
        "openfga_sdk.sync": sync_mod,
    }


class PolicyHttpBoundsTests(unittest.TestCase):
    def setUp(self) -> None:
        stubs = _base_stubs()
        self.version = _load_module("_citadel_policy_version_under_test", "src/citadel/policy/version.py", stubs)
        self.bootstrap = _load_module("_citadel_policy_bootstrap_under_test", "src/citadel/policy/bootstrap.py", stubs)
        stubs["citadel.policy"].bootstrap = self.bootstrap
        self.drift = _load_module("_citadel_policy_drift_under_test", "src/citadel/policy/drift.py", stubs)

    def test_version_get_json_bounds_read_and_rejects_oversized(self) -> None:
        oversized = _FakeResponse(b"{" + b"a" * (self.version.MAX_RESPONSE_BYTES + 10) + b"}")
        with patch.object(self.version, "open_url", return_value=oversized):
            with self.assertRaises(self.version.VersionUnavailable):
                self.version._get_json("http://example.invalid/stores", opener=None)
        self.assertEqual(oversized.read_sizes, [self.version.MAX_RESPONSE_BYTES + 1])

    def test_version_get_json_accepts_valid_dict(self) -> None:
        ok = _FakeResponse(json.dumps({"stores": [{"id": "s1", "name": "citadel"}]}).encode())
        with patch.object(self.version, "open_url", return_value=ok):
            data = self.version._get_json("http://example.invalid/stores", opener=None)
        self.assertEqual(data["stores"][0]["id"], "s1")

    def test_drift_latest_model_bounds_read_and_rejects_non_object(self) -> None:
        oversized = _FakeResponse(b"x" * (self.drift.MAX_RESPONSE_BYTES + 1))
        with patch.object(self.drift, "open_url", return_value=oversized), patch.object(
            self.drift, "auth_headers", return_value={}
        ):
            with self.assertRaises(_FakePolicyError):
                self.drift.latest_model("http://example.invalid", "store1")
        self.assertEqual(oversized.read_sizes, [self.drift.MAX_RESPONSE_BYTES + 1])

        non_obj = _FakeResponse(b"[]")
        with patch.object(self.drift, "open_url", return_value=non_obj), patch.object(
            self.drift, "auth_headers", return_value={}
        ):
            with self.assertRaises(_FakePolicyError):
                self.drift.latest_model("http://example.invalid", "store1")

    def test_bootstrap_bounds_read_and_rejects_repeating_continuation_token(self) -> None:
        oversized = _FakeResponse(b"x" * (self.bootstrap.MAX_RESPONSE_BYTES + 1))
        with patch.object(self.bootstrap, "open_url", return_value=oversized):
            with self.assertRaises(ValueError):
                self.bootstrap._admin_get("http://example.invalid", "/admin", "tok")
        self.assertEqual(oversized.read_sizes, [self.bootstrap.MAX_RESPONSE_BYTES + 1])

        def fake_open(*_args: object, **_kwargs: object) -> _FakeResponse:
            return _FakeResponse(json.dumps({"tuples": [], "continuation_token": "loop"}).encode())

        with patch.object(self.bootstrap, "open_url", side_effect=fake_open), patch.object(
            self.bootstrap, "auth_headers", return_value={}
        ):
            with self.assertRaises(_FakePolicyError):
                self.bootstrap.existing_tuples("http://example.invalid", "store1")


if __name__ == "__main__":
    unittest.main()
