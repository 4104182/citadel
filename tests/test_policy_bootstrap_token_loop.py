from __future__ import annotations

import importlib.util
import json
import signal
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
        "_citadel_policy_bootstrap_loop_test_mod",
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
            "_citadel_policy_bootstrap_loop_test_mod", path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_policy_bootstrap_loop_test_mod"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class _FakeResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, amt: int | None = None) -> bytes:
        return self._raw if amt is None else self._raw[:amt]


def _on_alarm(signum: int, frame: object) -> None:
    raise TimeoutError("existing_tuples hung")


class TestPolicyBootstrapTokenLoop(unittest.TestCase):
    def test_reads_multi_page_tuples_until_empty_token(self) -> None:
        mod = _load_bootstrap()
        pages = [
            {
                "tuples": [{"key": {"user": "u:1", "relation": "r", "object": "o:1"}}],
                "continuation_token": "tok-1",
            },
            {
                "tuples": [{"key": {"user": "u:2", "relation": "r", "object": "o:2"}}],
                "continuation_token": "",
            },
        ]
        idx = 0

        def fake_open(*args: object, **kwargs: object) -> _FakeResponse:
            nonlocal idx
            page = pages[idx]
            idx += 1
            return _FakeResponse(page)

        mod.open_url = fake_open
        self.assertEqual(
            mod.existing_tuples("http://openfga:8080", "store-1"),
            {("u:1", "r", "o:1"), ("u:2", "r", "o:2")},
        )

    def test_raises_on_repeated_continuation_token(self) -> None:
        mod = _load_bootstrap()
        mod.open_url = lambda *args, **kwargs: _FakeResponse(
            {"tuples": [], "continuation_token": "tok-1"}
        )
        old_handler = signal.signal(signal.SIGALRM, _on_alarm)
        try:
            signal.setitimer(signal.ITIMER_REAL, 0.2)
            with self.assertRaises(mod.PolicyError) as ctx:
                mod.existing_tuples("http://openfga:8080", "store-1")
            self.assertIn("repeated continuation_token", str(ctx.exception))
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old_handler)

    def test_raises_on_cyclic_continuation_tokens(self) -> None:
        mod = _load_bootstrap()
        pages = [
            {"tuples": [], "continuation_token": "tok-1"},
            {"tuples": [], "continuation_token": "tok-2"},
            {"tuples": [], "continuation_token": "tok-1"},
        ]
        idx = 0

        def fake_open(*args: object, **kwargs: object) -> _FakeResponse:
            nonlocal idx
            page = pages[idx % len(pages)]
            idx += 1
            return _FakeResponse(page)

        mod.open_url = fake_open
        old_handler = signal.signal(signal.SIGALRM, _on_alarm)
        try:
            signal.setitimer(signal.ITIMER_REAL, 0.2)
            with self.assertRaises(mod.PolicyError) as ctx:
                mod.existing_tuples("http://openfga:8080", "store-1")
            self.assertIn("repeated continuation_token", str(ctx.exception))
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old_handler)


if __name__ == "__main__":
    unittest.main()
