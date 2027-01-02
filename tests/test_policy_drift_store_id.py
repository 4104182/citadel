from __future__ import annotations

import importlib.util
import io
import json
import sys
import types
import unittest
from pathlib import Path


def _load_drift() -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "policy" / "drift.py"

    saved: dict[str, types.ModuleType | None] = {}
    names = [
        "openfga_sdk",
        "openfga_sdk.client",
        "openfga_sdk.client.models",
        "citadel",
        "citadel.net",
        "citadel.policy",
        "citadel.policy.openfga",
        "_citadel_policy_drift_store_id_test_mod",
    ]
    for name in names:
        saved[name] = sys.modules.get(name)

    try:
        mod_sdk = types.ModuleType("openfga_sdk")
        mod_sdk_client = types.ModuleType("openfga_sdk.client")
        mod_sdk_models = types.ModuleType("openfga_sdk.client.models")
        mod_sdk_models.ClientTuple = object

        pkg_citadel = types.ModuleType("citadel")
        mod_net = types.ModuleType("citadel.net")
        mod_net.open_url = lambda *args, **kwargs: None

        pkg_policy = types.ModuleType("citadel.policy")
        pkg_policy.PolicyError = type("PolicyError", (RuntimeError,), {})
        pkg_policy.bootstrap = types.ModuleType("citadel.policy.bootstrap")
        mod_openfga = types.ModuleType("citadel.policy.openfga")
        mod_openfga.auth_headers = lambda: {}
        mod_openfga.resolve_store_id = lambda api_url, store_name: "store-1"

        sys.modules["openfga_sdk"] = mod_sdk
        sys.modules["openfga_sdk.client"] = mod_sdk_client
        sys.modules["openfga_sdk.client.models"] = mod_sdk_models
        sys.modules["citadel"] = pkg_citadel
        sys.modules["citadel.net"] = mod_net
        sys.modules["citadel.policy"] = pkg_policy
        sys.modules["citadel.policy.openfga"] = mod_openfga

        spec = importlib.util.spec_from_file_location(
            "_citadel_policy_drift_store_id_test_mod", path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_policy_drift_store_id_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class _FakeResponse(io.BytesIO):
    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args) -> None:
        self.close()


class TestPolicyDriftStoreId(unittest.TestCase):
    def test_latest_model_percent_encodes_store_id(self) -> None:
        mod = _load_drift()
        seen_urls: list[str] = []

        def fake_open_url(request, timeout=20):
            seen_urls.append(request.full_url)
            return _FakeResponse(
                json.dumps({"authorization_models": [{"id": "model-1"}]}).encode("utf-8")
            )

        mod.open_url = fake_open_url
        self.assertEqual(
            mod.latest_model("http://openfga:8080", "store/123?x=1#frag"),
            {"id": "model-1"},
        )
        self.assertEqual(
            seen_urls,
            [
                "http://openfga:8080/stores/store%2F123%3Fx%3D1%23frag"
                "/authorization-models?page_size=1"
            ],
        )


if __name__ == "__main__":
    unittest.main()
