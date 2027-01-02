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
        "_citadel_policy_drift_test_mod",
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

        spec = importlib.util.spec_from_file_location("_citadel_policy_drift_test_mod", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_policy_drift_test_mod"] = module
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


class TestPolicyDriftResponseBound(unittest.TestCase):
    def test_accepts_bounded_valid_model_response(self) -> None:
        mod = _load_drift()
        resp = _FakeResponse(
            json.dumps({"authorization_models": [{"id": "m1"}]}).encode("utf-8")
        )
        mod.open_url = lambda *args, **kwargs: resp

        result = mod.latest_model("http://openfga:8080", "store-1")
        self.assertEqual(result, {"id": "m1"})
        self.assertEqual(resp.read_args, [mod.MAX_OPENFGA_RESPONSE_BYTES + 1])

    def test_rejects_oversized_openfga_model_response(self) -> None:
        mod = _load_drift()
        oversized = b'{"x":"' + b"a" * (mod.MAX_OPENFGA_RESPONSE_BYTES + 1) + b'"}'
        resp = _FakeResponse(oversized)
        mod.open_url = lambda *args, **kwargs: resp

        with self.assertRaises(mod.PolicyError) as ctx:
            mod.latest_model("http://openfga:8080", "store-1")
        self.assertIn("exceeded", str(ctx.exception))
        self.assertEqual(resp.read_args, [mod.MAX_OPENFGA_RESPONSE_BYTES + 1])


if __name__ == "__main__":
    unittest.main()
