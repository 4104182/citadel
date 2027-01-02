from __future__ import annotations

import importlib.util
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
        "citadel.policy.bootstrap",
        "citadel.policy.openfga",
        "_citadel_policy_drift_mv_test_mod",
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
        mod_bootstrap = types.ModuleType("citadel.policy.bootstrap")
        pkg_policy.bootstrap = mod_bootstrap

        mod_openfga = types.ModuleType("citadel.policy.openfga")
        mod_openfga.auth_headers = lambda: {}
        mod_openfga.resolve_store_id = lambda *args, **kwargs: "store-1"

        sys.modules["openfga_sdk"] = mod_sdk
        sys.modules["openfga_sdk.client"] = mod_sdk_client
        sys.modules["openfga_sdk.client.models"] = mod_sdk_models
        sys.modules["citadel"] = pkg_citadel
        sys.modules["citadel.net"] = mod_net
        sys.modules["citadel.policy"] = pkg_policy
        sys.modules["citadel.policy.bootstrap"] = mod_bootstrap
        sys.modules["citadel.policy.openfga"] = mod_openfga

        spec = importlib.util.spec_from_file_location(
            "_citadel_policy_drift_mv_test_mod", path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_policy_drift_mv_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class _FakeResponse:
    def __init__(self, payload: object) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, amt: int | None = None) -> bytes:
        return self._raw if amt is None else self._raw[:amt]


class TestPolicyDriftModelValidation(unittest.TestCase):
    def test_accepts_valid_model_object(self) -> None:
        mod = _load_drift()
        mod.open_url = lambda *args, **kwargs: _FakeResponse(
            {"authorization_models": [{"id": "m1"}]}
        )
        self.assertEqual(mod.latest_model("http://openfga:8080", "store-1"), {"id": "m1"})

    def test_rejects_malformed_model_pages_with_policy_error(self) -> None:
        mod = _load_drift()
        for bad_page in (
            [],
            None,
            {"authorization_models": "not-a-list"},
            {"authorization_models": [None]},
            {"authorization_models": [123]},
        ):
            mod.open_url = lambda *args, _p=bad_page, **kwargs: _FakeResponse(_p)
            with self.subTest(bad_page=bad_page):
                with self.assertRaises(mod.PolicyError):
                    mod.latest_model("http://openfga:8080", "store-1")


if __name__ == "__main__":
    unittest.main()
