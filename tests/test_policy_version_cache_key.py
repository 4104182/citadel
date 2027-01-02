from __future__ import annotations

import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock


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
        "_citadel_policy_version_cache_key_test_mod",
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
            "_citadel_policy_version_cache_key_test_mod", path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_policy_version_cache_key_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class TestPolicyVersionCacheKey(unittest.TestCase):
    def test_refetches_when_store_or_url_changes_within_ttl(self) -> None:
        mod = _load_version()
        calls: list[tuple[str, str, str]] = []

        def fake_fetch(api_url: str, store_name: str, opener: object) -> str:
            explicit = os.environ.get("OPENFGA_STORE_ID", "").strip()
            calls.append((api_url, store_name, explicit))
            return f"model-{len(calls)}"

        mod._fetch_authorization_model_id = fake_fetch

        with mock.patch.dict(
            os.environ,
            {
                "OPENFGA_API_URL": "http://fga-1:8080",
                "OPENFGA_STORE_NAME": "citadel",
                "OPENFGA_STORE_ID": "",
            },
            clear=False,
        ):
            self.assertEqual(mod.authorization_model_id(), "model-1")
            # Same key hits cache.
            self.assertEqual(mod.authorization_model_id(), "model-1")

        # Changing OPENFGA_STORE_NAME must not return store-1's model id.
        with mock.patch.dict(
            os.environ,
            {
                "OPENFGA_API_URL": "http://fga-1:8080",
                "OPENFGA_STORE_NAME": "other-store",
                "OPENFGA_STORE_ID": "",
            },
            clear=False,
        ):
            self.assertEqual(mod.authorization_model_id(), "model-2")

        # Changing OPENFGA_API_URL must refetch.
        with mock.patch.dict(
            os.environ,
            {
                "OPENFGA_API_URL": "http://fga-2:8080",
                "OPENFGA_STORE_NAME": "other-store",
                "OPENFGA_STORE_ID": "",
            },
            clear=False,
        ):
            self.assertEqual(mod.authorization_model_id(), "model-3")

        # Setting OPENFGA_STORE_ID must refetch.
        with mock.patch.dict(
            os.environ,
            {
                "OPENFGA_API_URL": "http://fga-2:8080",
                "OPENFGA_STORE_NAME": "other-store",
                "OPENFGA_STORE_ID": "store-override",
            },
            clear=False,
        ):
            self.assertEqual(mod.authorization_model_id(), "model-4")

        self.assertEqual(len(calls), 4)


if __name__ == "__main__":
    unittest.main()
