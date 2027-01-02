from __future__ import annotations

import importlib.util
import io
import json
import sys
import types
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "src" / "citadel" / "policy" / "drift.py"


def _load_drift():
    openfga_sdk = types.ModuleType("openfga_sdk")
    openfga_client = types.ModuleType("openfga_sdk.client")
    openfga_models = types.ModuleType("openfga_sdk.client.models")

    class ClientTuple:
        def __init__(self, user, relation, object):
            self.user = user
            self.relation = relation
            self.object = object

    openfga_models.ClientTuple = ClientTuple
    openfga_client.models = openfga_models
    openfga_sdk.client = openfga_client

    citadel_pkg = types.ModuleType("citadel")
    net_mod = types.ModuleType("citadel.net")
    net_mod.open_url = lambda req, timeout=None: None

    policy_pkg = types.ModuleType("citadel.policy")

    class PolicyError(RuntimeError):
        pass

    policy_pkg.PolicyError = PolicyError

    bootstrap_mod = types.ModuleType("citadel.policy.bootstrap")
    bootstrap_mod.MODEL_PATH = ""
    bootstrap_mod.tuples_for = lambda subs: []
    bootstrap_mod.sub_ids = lambda: {}
    bootstrap_mod.existing_tuples = lambda api_url, store_id: set()

    openfga_mod = types.ModuleType("citadel.policy.openfga")
    openfga_mod.auth_headers = lambda: {}
    openfga_mod.resolve_store_id = lambda api_url, name: "store-1"

    names = (
        "openfga_sdk",
        "openfga_sdk.client",
        "openfga_sdk.client.models",
        "citadel",
        "citadel.net",
        "citadel.policy",
        "citadel.policy.bootstrap",
        "citadel.policy.openfga",
    )
    prev = {k: sys.modules.get(k) for k in names}
    sys.modules["openfga_sdk"] = openfga_sdk
    sys.modules["openfga_sdk.client"] = openfga_client
    sys.modules["openfga_sdk.client.models"] = openfga_models
    sys.modules["citadel"] = citadel_pkg
    sys.modules["citadel.net"] = net_mod
    sys.modules["citadel.policy"] = policy_pkg
    sys.modules["citadel.policy.bootstrap"] = bootstrap_mod
    sys.modules["citadel.policy.openfga"] = openfga_mod
    try:
        spec = importlib.util.spec_from_file_location("citadel.policy.drift", MODULE_PATH)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["citadel.policy.drift"] = mod
        spec.loader.exec_module(mod)
        return mod, PolicyError
    finally:
        for k, v in prev.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


drift, PolicyError = _load_drift()


class PolicyDriftValidationTests(unittest.TestCase):
    def test_types_rejects_non_list_type_definitions(self) -> None:
        for bad in ({}, "user", 42):
            with self.subTest(bad=bad):
                with self.assertRaises(PolicyError):
                    drift._types({"type_definitions": bad})

    def test_model_problems_rejects_non_dict_inputs(self) -> None:
        valid = {"schema_version": "1.1", "type_definitions": []}
        with self.assertRaises(PolicyError):
            drift.model_problems([], valid)  # type: ignore[arg-type]
        with self.assertRaises(PolicyError):
            drift.model_problems(valid, "bad")  # type: ignore[arg-type]

    def test_latest_model_rejects_empty_store_id(self) -> None:
        for bad in ("", "   ", None):
            with self.subTest(bad=bad):
                with self.assertRaises(PolicyError):
                    drift.latest_model("http://openfga:8080", bad)  # type: ignore[arg-type]

    def test_latest_model_strips_trailing_slash_from_api_url(self) -> None:
        seen_urls: list[str] = []

        def fake_open(req, timeout=None):
            seen_urls.append(req.full_url)
            body = json.dumps({"authorization_models": [{"id": "m1"}]}).encode("utf-8")
            return nullcontext(io.BytesIO(body))

        with patch.object(drift, "open_url", side_effect=fake_open):
            model = drift.latest_model("http://openfga:8080/", "store-1")
        self.assertEqual(model["id"], "m1")
        self.assertEqual(
            seen_urls,
            ["http://openfga:8080/stores/store-1/authorization-models?page_size=1"],
        )

    def test_model_problems_matches_identical_models(self) -> None:
        model = {"schema_version": "1.1", "type_definitions": [{"type": "user"}]}
        self.assertEqual(drift.model_problems(model, model), ())


if __name__ == "__main__":
    unittest.main()
