import importlib.util
import os
import pathlib
import sys
import types
import unittest
from unittest.mock import patch


ACT_PATH = (
    pathlib.Path(__file__).resolve().parents[1]
    / "src"
    / "citadel"
    / "workflows"
    / "activities.py"
)
DEFAULT_LIMIT = 8192


def _stub_module(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


class _Dummy:
    pass


def _build_stubs() -> dict[str, types.ModuleType]:
    activity_stub = types.SimpleNamespace(
        defn=lambda *a, **k: (lambda fn: fn) if (not a or not callable(a[0])) else a[0]
    )
    return {
        "temporalio": _stub_module("temporalio", activity=activity_stub),
        "citadel": _stub_module(
            "citadel",
            dlp=_stub_module("citadel.dlp"),
            metrics=_stub_module("citadel.metrics"),
            tool_outputs=_stub_module("citadel.tool_outputs"),
        ),
        "citadel.approval_requests": _stub_module(
            "citadel.approval_requests",
            attach_review=None,
            expire_request=None,
            record_request=None,
        ),
        "citadel.audit": _stub_module("citadel.audit", AuditLedger=_Dummy),
        "citadel.db": _stub_module("citadel.db", tenant_connection=None),
        "citadel.hashing": _stub_module("citadel.hashing", arguments_hash=None),
        "citadel.identity": _stub_module("citadel.identity", IdentityError=Exception),
        "citadel.identity.run_token": _stub_module(
            "citadel.identity.run_token",
            WORKER_AUDIENCE="worker",
            bind_identity=None,
            public_key_from_env=None,
            verify_run_token=None,
        ),
        "citadel.net": _stub_module("citadel.net", open_url=None),
        "citadel.operator": _stub_module("citadel.operator"),
        "citadel.operator.diff": _stub_module("citadel.operator.diff", REVIEWABLE=frozenset()),
        "citadel.policy": _stub_module(
            "citadel.policy",
            AuthorizationRequest=_Dummy,
            RelationChecker=_Dummy,
            RunStore=_Dummy,
            authorize=None,
        ),
        "citadel.policy.catalog": _stub_module(
            "citadel.policy.catalog", ToolSpec=_Dummy, load_catalog=None
        ),
        "citadel.research": _stub_module(
            "citadel.research", external_flags=None, label_untrusted=None
        ),
        "citadel.research.client": _stub_module(
            "citadel.research.client",
            ResearchError=Exception,
            ResearchRefused=Exception,
            search_web=None,
            fetch_page=None,
        ),
        "citadel.telemetry": _stub_module(
            "citadel.telemetry", record_root_span=None, record_span=None
        ),
        "citadel.tools": _stub_module("citadel.tools"),
        "citadel.tools.bounds": _stub_module(
            "citadel.tools.bounds", DEFAULT_EVENT_LIMIT=DEFAULT_LIMIT, bound=None
        ),
        "citadel.workflows": _stub_module("citadel.workflows"),
        "citadel.workflows.payloads": _stub_module("citadel.workflows.payloads", PlanStep=_Dummy),
        "citadel.workflows.types": _stub_module(
            "citadel.workflows.types",
            PolicyOutcome=_Dummy,
            RunEnd=_Dummy,
            ToolCall=_Dummy,
            ToolResult=_Dummy,
        ),
    }


def _load_activities(env_value: str | None):
    stubs = _build_stubs()
    saved = {name: sys.modules.get(name) for name in stubs}
    saved["_citadel_activities_env_test"] = sys.modules.get("_citadel_activities_env_test")
    env_patch = {} if env_value is None else {"CITADEL_EVENT_OUTPUT_MAX_BYTES": env_value}
    try:
        sys.modules.update(stubs)
        with patch.dict(os.environ, env_patch, clear=False):
            if env_value is None:
                os.environ.pop("CITADEL_EVENT_OUTPUT_MAX_BYTES", None)
            spec = importlib.util.spec_from_file_location("_citadel_activities_env_test", ACT_PATH)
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


class TestWorkflowActivitiesEventOutputEnv(unittest.TestCase):
    def test_invalid_or_non_positive_env_falls_back_to_default(self):
        for raw in ("", "   ", "bad", "0", "-100"):
            with self.subTest(raw=raw):
                mod = _load_activities(raw)
                self.assertEqual(mod.EVENT_OUTPUT_LIMIT, DEFAULT_LIMIT)

    def test_valid_positive_env_is_used(self):
        mod = _load_activities(" 4096 ")
        self.assertEqual(mod.EVENT_OUTPUT_LIMIT, 4096)
        mod_default = _load_activities(None)
        self.assertEqual(mod_default.EVENT_OUTPUT_LIMIT, DEFAULT_LIMIT)


if __name__ == "__main__":
    unittest.main()
