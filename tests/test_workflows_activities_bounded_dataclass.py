"""Regression tests for Bounded dataclass and _reject_json_constant in workflows.activities."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest

_MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "workflows" / "activities.py"


def _ensure_stub(name: str, **attrs: object) -> types.ModuleType:
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod
    return mod


def _noop_decorator(*args: object, **kwargs: object):
    def _wrap(fn):
        return fn
    return _wrap if not (len(args) == 1 and callable(args[0]) and not kwargs) else args[0]


_activity = types.SimpleNamespace(defn=_noop_decorator)
_ensure_stub("temporalio", activity=_activity)
_ensure_stub("citadel", dlp=object(), metrics=object(), tool_outputs=object())
_ensure_stub("citadel.approval_requests", attach_review=object(), expire_request=object(), record_request=object())
_ensure_stub("citadel.audit", AuditLedger=object)
_ensure_stub("citadel.db", tenant_connection=object())
_ensure_stub("citadel.hashing", arguments_hash=object())
_ensure_stub("citadel.identity", IdentityError=Exception)
_ensure_stub(
    "citadel.identity.run_token",
    WORKER_AUDIENCE="worker",
    bind_identity=object(),
    public_key_from_env=object(),
    verify_run_token=object(),
)
_ensure_stub("citadel.net", open_url=object())
_ensure_stub("citadel.operator.diff", REVIEWABLE=())
_ensure_stub("citadel.policy", AuthorizationRequest=object, RelationChecker=object, RunStore=object, authorize=object())
_ensure_stub("citadel.policy.catalog", ToolSpec=object, load_catalog=object())
_ensure_stub("citadel.research", external_flags=object(), label_untrusted=object())
_ensure_stub("citadel.research.client", ResearchError=Exception, ResearchRefused=Exception, search_web=object(), fetch_page=object())
_ensure_stub("citadel.telemetry", record_root_span=object(), record_span=object())
_ensure_stub("citadel.tools.bounds", DEFAULT_EVENT_LIMIT=8192, bound=object())
_ensure_stub("citadel.workflows.payloads", PlanStep=object)
_ensure_stub("citadel.workflows.types", PolicyOutcome=object, RunEnd=object, ToolCall=object, ToolResult=object)

_SPEC = importlib.util.spec_from_file_location("citadel_workflows_activities_test_bounded", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

Bounded = _MOD.Bounded
_reject_json_constant = _MOD._reject_json_constant


class TestActivitiesBoundedDataclass(unittest.TestCase):
    def test_bounded_is_frozen_dataclass(self) -> None:
        item = Bounded(payload={"stdout": "ok"}, dropped={"stdout": "sha256:abc"})
        self.assertEqual(item.payload, {"stdout": "ok"})
        self.assertEqual(item.dropped, {"stdout": "sha256:abc"})
        self.assertEqual(item, Bounded(payload={"stdout": "ok"}, dropped={"stdout": "sha256:abc"}))
        with self.assertRaises(AttributeError):
            item.payload = {}  # type: ignore[misc]

    def test_reject_json_constant_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            _reject_json_constant("NaN")


if __name__ == "__main__":
    unittest.main()
