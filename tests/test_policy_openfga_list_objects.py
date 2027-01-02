from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _load_openfga() -> tuple[types.ModuleType, type[RuntimeError]]:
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
        "_citadel_policy_openfga_list_objects_test_mod",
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

        class _ListObjectsReq:
            def __init__(self, **kwargs: object) -> None:
                self.kwargs = kwargs

        mod_sdk_list_objects.ClientListObjectsRequest = _ListObjectsReq
        mod_sdk_sync = types.ModuleType("openfga_sdk.sync")
        mod_sdk_sync.OpenFgaClient = object

        pkg_citadel = types.ModuleType("citadel")
        mod_env = types.ModuleType("citadel.env")
        mod_env.bearer_header = lambda env_name: {}

        policy_error = type("PolicyError", (RuntimeError,), {})
        pkg_policy = types.ModuleType("citadel.policy")
        pkg_policy.PolicyError = policy_error
        mod_docs = types.ModuleType("citadel.policy.documents")
        mod_docs.uri_of = lambda name: name.removeprefix("document:")
        pkg_policy.documents = mod_docs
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
            "_citadel_policy_openfga_list_objects_test_mod", path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_policy_openfga_list_objects_test_mod"] = module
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

    def list_objects(self, req: object) -> object:
        return self._response


class TestPolicyOpenFgaListObjects(unittest.TestCase):
    def test_rejects_non_list_objects_and_non_string_entries(self) -> None:
        mod, policy_error = _load_openfga()
        for bad in ("document:abc", {"document:abc": True}, 123, ["document:a", 42]):
            with self.subTest(bad=bad):
                checker = mod.OpenFgaChecker(_FakeClient(types.SimpleNamespace(objects=bad)))
                with self.assertRaises(policy_error):
                    checker.readable_documents(user="alice")

    def test_accepts_none_and_valid_string_list(self) -> None:
        mod, _ = _load_openfga()
        checker_none = mod.OpenFgaChecker(_FakeClient(types.SimpleNamespace(objects=None)))
        self.assertEqual(checker_none.readable_documents(user="alice"), [])
        checker_ok = mod.OpenFgaChecker(
            _FakeClient(types.SimpleNamespace(objects=["document:b", "document:a"]))
        )
        self.assertEqual(checker_ok.readable_documents(user="alice"), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
