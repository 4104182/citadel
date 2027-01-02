import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "src" / "citadel" / "tools" / "runner.py"


def _reload_with_env(env: dict[str, str]):
    fastapi_stub = types.ModuleType("fastapi")
    fastapi_stub.Depends = lambda x: x
    fastapi_stub.FastAPI = lambda **_kw: types.SimpleNamespace(
        get=lambda *_a, **_k: (lambda fn: fn),
        post=lambda *_a, **_k: (lambda fn: fn),
    )
    fastapi_stub.HTTPException = Exception

    pydantic_stub = types.ModuleType("pydantic")
    pydantic_stub.BaseModel = object
    pydantic_stub.ConfigDict = lambda **_kw: {}

    citadel_stub = types.ModuleType("citadel")
    citadel_stub.__version__ = "0.0.0"
    citadel_stub.dlp = types.SimpleNamespace()

    env_stub = types.ModuleType("citadel.env")
    env_stub.schema_endpoints = lambda **_kw: {}
    env_stub.secret = lambda _n: ""

    id_stub = types.ModuleType("citadel.identity")
    id_stub.IdentityError = Exception
    bearer_stub = types.ModuleType("citadel.identity.bearer")
    bearer_stub.require_run_token = lambda **_kw: None
    rt_stub = types.ModuleType("citadel.identity.run_token")
    rt_stub.RUNNER_AUDIENCE = "runner"
    rt_stub.RunContext = object
    rt_stub.bind_identity = lambda *a, **kw: None

    limits_stub = types.ModuleType("citadel.limits")
    limits_stub.BoundedArguments = dict

    pol_stub = types.ModuleType("citadel.policy")
    cat_stub = types.ModuleType("citadel.policy.catalog")
    cat_stub.load_catalog = lambda *a, **kw: {}

    tools_stub = types.ModuleType("citadel.tools")
    tools_stub.CommandDenied = Exception
    tools_stub.build_argv = lambda *a, **kw: []
    tools_stub.codemode = types.SimpleNamespace()

    bounds_stub = types.ModuleType("citadel.tools.bounds")
    bounds_stub.DEFAULT_OUTPUT_LIMIT = 65_536
    bounds_stub.Bounded = object
    bounds_stub.bound = lambda text, limit=65_536: text

    mods = {
        "fastapi": fastapi_stub,
        "pydantic": pydantic_stub,
        "citadel": citadel_stub,
        "citadel.env": env_stub,
        "citadel.identity": id_stub,
        "citadel.identity.bearer": bearer_stub,
        "citadel.identity.run_token": rt_stub,
        "citadel.limits": limits_stub,
        "citadel.policy": pol_stub,
        "citadel.policy.catalog": cat_stub,
        "citadel.tools": tools_stub,
        "citadel.tools.bounds": bounds_stub,
    }
    saved = {name: sys.modules.get(name) for name in mods}
    sys.modules.update(mods)
    try:
        with mock.patch.dict(os.environ, env, clear=False):
            spec = importlib.util.spec_from_file_location("tools_runner_env_test", SCRIPT)
            assert spec is not None and spec.loader is not None
            mod = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = mod
            spec.loader.exec_module(mod)
            return mod
    finally:
        for name, prev in saved.items():
            if prev is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = prev


class TestToolsRunnerEnvValidation(unittest.TestCase):
    def test_invalid_or_non_positive_max_output_bytes_falls_back(self):
        for bad in ("", "not-a-number", "0", "-10"):
            with self.subTest(value=bad):
                mod = _reload_with_env({"CITADEL_TOOL_OUTPUT_MAX_BYTES": bad})
                self.assertEqual(mod.MAX_OUTPUT_BYTES, 65_536)

    def test_valid_positive_override_is_respected(self):
        mod = _reload_with_env({"CITADEL_TOOL_OUTPUT_MAX_BYTES": "4096"})
        self.assertEqual(mod.MAX_OUTPUT_BYTES, 4096)


if __name__ == "__main__":
    unittest.main()
