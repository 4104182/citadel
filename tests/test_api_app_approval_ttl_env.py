import importlib.util
import os
import pathlib
import sys
import types
import unittest
from unittest.mock import patch


APP_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "api" / "app.py"
DEFAULT_TTL = 900


def _stub_module(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


class _Dummy:
    def __init__(self, *args, **kwargs):
        pass

    def __getitem__(self, item):
        return self


class _DummyFastAPI:
    def __init__(self, *args, **kwargs):
        pass

    def _decorator(self, *args, **kwargs):
        def wrap(fn):
            return fn

        return wrap

    get = post = put = delete = patch = middleware = exception_handler = _decorator


def _build_stubs() -> dict[str, types.ModuleType]:
    class _BaseModel:
        pass

    def _field(*args, **kwargs):
        return None

    return {
        "jwt": _stub_module("jwt"),
        "cryptography": _stub_module("cryptography"),
        "cryptography.hazmat": _stub_module("cryptography.hazmat"),
        "cryptography.hazmat.primitives": _stub_module("cryptography.hazmat.primitives"),
        "cryptography.hazmat.primitives.asymmetric": _stub_module(
            "cryptography.hazmat.primitives.asymmetric"
        ),
        "cryptography.hazmat.primitives.asymmetric.ed25519": _stub_module(
            "cryptography.hazmat.primitives.asymmetric.ed25519", Ed25519PrivateKey=_Dummy
        ),
        "fastapi": _stub_module(
            "fastapi",
            Depends=lambda fn=None: fn,
            FastAPI=_DummyFastAPI,
            Header=lambda *a, **k: None,
            HTTPException=Exception,
            Response=_Dummy,
        ),
        "pydantic": _stub_module(
            "pydantic",
            BaseModel=_BaseModel,
            ConfigDict=lambda **kwargs: kwargs,
            Field=_field,
        ),
        "starlette": _stub_module("starlette"),
        "starlette.concurrency": _stub_module(
            "starlette.concurrency", run_in_threadpool=lambda fn, *a, **k: fn(*a, **k)
        ),
        "citadel": _stub_module(
            "citadel",
            __version__="0.0.0",
            dlp=_stub_module("citadel.dlp"),
            metrics=_stub_module("citadel.metrics"),
            telemetry=_stub_module("citadel.telemetry"),
            tool_outputs=_stub_module("citadel.tool_outputs"),
        ),
        "citadel.approval_requests": _stub_module(
            "citadel.approval_requests", close_request=lambda *a, **k: None
        ),
        "citadel.audit": _stub_module("citadel.audit", AuditLedger=_Dummy),
        "citadel.contracts": _stub_module(
            "citadel.contracts",
            APPROVE_SIGNAL="approve",
            DEFAULT_APPROVAL_TTL_SECONDS=DEFAULT_TTL,
            MAX_PLAN_NODES=16,
            ORCHESTRATOR_QUEUE="orchestrator",
            RUN_WORKFLOW="run",
            ApprovalDecision=_Dummy,
            RunInput=_Dummy,
        ),
        "citadel.db": _stub_module("citadel.db", tenant_connection=None),
        "citadel.entitlements": _stub_module("citadel.entitlements", Entitlements=_Dummy),
        "citadel.env": _stub_module(
            "citadel.env", schema_endpoints=lambda *a, **k: None, secret=lambda *a, **k: ""
        ),
        "citadel.hashing": _stub_module("citadel.hashing", arguments_hash=lambda *a, **k: ""),
        "citadel.identity": _stub_module(
            "citadel.identity",
            IdentityError=Exception,
            KeycloakVerifier=_Dummy,
            Principal=_Dummy,
            mint_run_token=lambda *a, **k: "",
            verify_run_token=lambda *a, **k: None,
        ),
        "citadel.identity.run_token": _stub_module(
            "citadel.identity.run_token",
            API_AUDIENCE="api",
            DEFAULT_TTL_SECONDS=3600,
            private_key_from_env=lambda: None,
        ),
        "citadel.limits": _stub_module(
            "citadel.limits", MAX_REASON_CHARS=500, BoundedArguments=dict
        ),
        "citadel.policy": _stub_module(
            "citadel.policy",
            ApprovalAuthorization=_Dummy,
            AuthorizationRequest=_Dummy,
            PolicyError=Exception,
            RelationChecker=_Dummy,
            authorize=lambda *a, **k: None,
            authorize_approval=lambda *a, **k: None,
        ),
        "citadel.policy.openfga": _stub_module(
            "citadel.policy.openfga", build_checker=lambda *a, **k: None
        ),
        "citadel.ratelimit": _stub_module(
            "citadel.ratelimit",
            RunBudget=_Dummy,
            approvals_per_minute=lambda *a, **k: None,
            runs_per_minute=lambda *a, **k: None,
        ),
        "citadel.reads": _stub_module(
            "citadel.reads",
            AUDIT_SORTS=frozenset(),
            PAGE_LIMIT=100,
            RUN_SORTS=frozenset(),
            AuditQuery=_Dummy,
            RunQuery=_Dummy,
            order_by=lambda *a, **k: "",
        ),
        "citadel.retrieval": _stub_module("citadel.retrieval"),
        "citadel.retrieval.errors": _stub_module(
            "citadel.retrieval.errors", QueryRefused=Exception
        ),
        "citadel.routing": _stub_module(
            "citadel.routing",
            SELECTED=(),
            Route=_Dummy,
            RoutingError=Exception,
            load_table=lambda *a, **k: None,
            route=lambda *a, **k: (),
        ),
        "citadel.runs": _stub_module("citadel.runs", PostgresRunStore=_Dummy),
        "citadel.skills": _stub_module(
            "citadel.skills",
            SkillPack=_Dummy,
            SkillPackError=Exception,
            SkillPackMissing=Exception,
            load_pack=lambda *a, **k: None,
        ),
    }


def _load_app(env_value: str | None):
    stubs = _build_stubs()
    saved = {name: sys.modules.get(name) for name in stubs}
    saved["_citadel_api_app_under_test"] = sys.modules.get("_citadel_api_app_under_test")
    env_patch = {} if env_value is None else {"CITADEL_APPROVAL_TTL_SECONDS": env_value}
    try:
        sys.modules.update(stubs)
        with patch.dict(os.environ, env_patch, clear=False):
            if env_value is None:
                os.environ.pop("CITADEL_APPROVAL_TTL_SECONDS", None)
            spec = importlib.util.spec_from_file_location("_citadel_api_app_under_test", APP_PATH)
            assert spec and spec.loader
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            return module
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class TestApiAppApprovalTtlEnv(unittest.TestCase):
    def test_invalid_or_non_positive_env_falls_back_to_default(self):
        for raw in ("", "   ", "abc", "0", "-30"):
            with self.subTest(raw=raw):
                mod = _load_app(raw)
                self.assertEqual(mod.APPROVAL_TTL_SECONDS, DEFAULT_TTL)

    def test_valid_positive_env_is_used(self):
        mod = _load_app(" 120 ")
        self.assertEqual(mod.APPROVAL_TTL_SECONDS, 120)
        mod_default = _load_app(None)
        self.assertEqual(mod_default.APPROVAL_TTL_SECONDS, DEFAULT_TTL)


if __name__ == "__main__":
    unittest.main()
