from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


def _load_version() -> types.ModuleType:
    repo_root = Path(__file__).resolve().parents[1]
    path = repo_root / "src" / "citadel" / "policy" / "version.py"

    saved: dict[str, types.ModuleType | None] = {}
    names = [
        "citadel",
        "citadel.env",
        "citadel.net",
        "citadel.policy",
        "citadel.policy.openfga",
        "_citadel_policy_version_store_id_test_mod",
    ]
    for name in names:
        saved[name] = sys.modules.get(name)

    try:
        pkg_citadel = types.ModuleType("citadel")
        mod_env = types.ModuleType("citadel.env")
        mod_env.bearer_header = lambda env_name: {}
        mod_net = types.ModuleType("citadel.net")
        mod_net.open_url = lambda *args, **kwargs: None

        pkg_policy = types.ModuleType("citadel.policy")
        mod_openfga = types.ModuleType("citadel.policy.openfga")
        mod_openfga.TOKEN_ENV = "OPENFGA_TOKEN"

        sys.modules["citadel"] = pkg_citadel
        sys.modules["citadel.env"] = mod_env
        sys.modules["citadel.net"] = mod_net
        sys.modules["citadel.policy"] = pkg_policy
        sys.modules["citadel.policy.openfga"] = mod_openfga

        spec = importlib.util.spec_from_file_location(
            "_citadel_policy_version_store_id_test_mod", path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_policy_version_store_id_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class TestPolicyVersionStoreId(unittest.TestCase):
    def test_fetch_authorization_model_id_percent_encodes_store_id(self) -> None:
        mod = _load_version()
        seen_urls: list[str] = []

        mod._store_id = lambda api_url, store_name, opener: "store/123?x=1#frag"

        def fake_get_json(url: str, opener):
            seen_urls.append(url)
            return {"authorization_models": [{"id": "model-1"}]}

        mod._get_json = fake_get_json
        self.assertEqual(
            mod._fetch_authorization_model_id("http://openfga:8080", "citadel", None),
            "model-1",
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
