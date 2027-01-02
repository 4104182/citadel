from __future__ import annotations

import importlib.util
import json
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
        "_citadel_policy_version_test_mod",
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

        spec = importlib.util.spec_from_file_location("_citadel_policy_version_test_mod", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["_citadel_policy_version_test_mod"] = module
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


class TestPolicyVersionResponseBound(unittest.TestCase):
    def test_accepts_bounded_valid_object(self) -> None:
        mod = _load_version()
        resp = _FakeResponse(json.dumps({"stores": []}).encode("utf-8"))
        mod.open_url = lambda *args, **kwargs: resp

        result = mod._get_json("http://openfga:8080/stores?page_size=100", None)
        self.assertEqual(result, {"stores": []})
        self.assertEqual(resp.read_args, [mod.MAX_OPENFGA_RESPONSE_BYTES + 1])

    def test_rejects_oversized_openfga_response(self) -> None:
        mod = _load_version()
        oversized = b'{"x":"' + b"a" * (mod.MAX_OPENFGA_RESPONSE_BYTES + 1) + b'"}'
        resp = _FakeResponse(oversized)
        mod.open_url = lambda *args, **kwargs: resp

        with self.assertRaises(mod.VersionUnavailable) as ctx:
            mod._get_json("http://openfga:8080/stores?page_size=100", None)
        self.assertIn("exceeded", str(ctx.exception))
        self.assertEqual(resp.read_args, [mod.MAX_OPENFGA_RESPONSE_BYTES + 1])


if __name__ == "__main__":
    unittest.main()
