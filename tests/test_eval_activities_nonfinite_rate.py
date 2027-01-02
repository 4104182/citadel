from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest
from dataclasses import dataclass
from unittest import mock

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC_ROOT = _REPO_ROOT / "src"


def _load_eval_activities() -> tuple[types.ModuleType, list[str]]:
    """Load citadel.workflows.eval_activities directly without optional packages."""
    recorded_statuses: list[str] = []
    mod_name = "citadel_eval_activities_under_test"

    created_stubs: list[str] = []

    def _ensure_stub(name: str, module: types.ModuleType) -> None:
        if name not in sys.modules:
            sys.modules[name] = module
            created_stubs.append(name)

    temporalio_stub = types.ModuleType("temporalio")
    temporalio_stub.activity = types.SimpleNamespace(defn=lambda fn: fn)  # type: ignore[attr-defined]
    _ensure_stub("temporalio", temporalio_stub)

    citadel_pkg = types.ModuleType("citadel")
    citadel_pkg.__path__ = [str(_SRC_ROOT / "citadel")]  # type: ignore[attr-defined]
    _ensure_stub("citadel", citadel_pkg)

    dlp_stub = types.ModuleType("citadel.dlp")
    dlp_stub.DlpUnavailable = RuntimeError  # type: ignore[attr-defined]
    dlp_stub.gate = lambda *args, **kwargs: ("", {})  # type: ignore[attr-defined]
    _ensure_stub("citadel.dlp", dlp_stub)

    metrics_stub = types.ModuleType("citadel.metrics")
    metrics_stub.eval_sample = recorded_statuses.append  # type: ignore[attr-defined]
    _ensure_stub("citadel.metrics", metrics_stub)

    audit_stub = types.ModuleType("citadel.audit")
    audit_stub.AuditLedger = object  # type: ignore[attr-defined]
    _ensure_stub("citadel.audit", audit_stub)

    db_stub = types.ModuleType("citadel.db")
    db_stub.tenant_connection = lambda *args, **kwargs: None  # type: ignore[attr-defined]
    _ensure_stub("citadel.db", db_stub)

    evals_pkg = types.ModuleType("citadel.evals")
    evals_pkg.__path__ = [str(_SRC_ROOT / "citadel" / "evals")]  # type: ignore[attr-defined]
    _ensure_stub("citadel.evals", evals_pkg)

    baseline_stub = types.ModuleType("citadel.evals.baseline")
    _ensure_stub("citadel.evals.baseline", baseline_stub)

    @dataclass(frozen=True)
    class FakePolicy:
        rate: float
        day: str = "2027-01-02"

    online_stub = types.ModuleType("citadel.evals.online")
    online_stub.Policy = FakePolicy  # type: ignore[attr-defined]
    online_stub.DatasetError = RuntimeError  # type: ignore[attr-defined]
    online_stub.policy_from_env = lambda: FakePolicy(rate=0.0)  # type: ignore[attr-defined]
    _ensure_stub("citadel.evals.online", online_stub)

    recorder_stub = types.ModuleType("citadel.evals.recorder")
    recorder_stub.export_run = lambda *args, **kwargs: None  # type: ignore[attr-defined]
    _ensure_stub("citadel.evals.recorder", recorder_stub)

    wf_pkg = types.ModuleType("citadel.workflows")
    wf_pkg.__path__ = [str(_SRC_ROOT / "citadel" / "workflows")]  # type: ignore[attr-defined]
    _ensure_stub("citadel.workflows", wf_pkg)

    wf_types_stub = types.ModuleType("citadel.workflows.types")
    wf_types_stub.MAX_ATTEMPTS = 3  # type: ignore[attr-defined]
    wf_types_stub.EvalSample = object  # type: ignore[attr-defined]
    _ensure_stub("citadel.workflows.types", wf_types_stub)

    spec = importlib.util.spec_from_file_location(
        mod_name,
        _SRC_ROOT / "citadel" / "workflows" / "eval_activities.py",
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    try:
        spec.loader.exec_module(mod)
    finally:
        for name in reversed(created_stubs):
            sys.modules.pop(name, None)

    return mod, recorded_statuses


ea, _STATUSES = _load_eval_activities()


class EvalPolicyNonFiniteRateTests(unittest.TestCase):
    def setUp(self) -> None:
        _STATUSES.clear()

    def test_nan_rate_disables_sampler(self) -> None:
        with (
            mock.patch.dict("os.environ", {"MLFLOW_TRACKING_URI": "http://mlflow.local"}, clear=False),
            mock.patch.object(ea.eval_online, "policy_from_env", return_value=ea.eval_online.Policy(rate=float("nan"))),
        ):
            self.assertIsNone(ea._eval_policy())
        self.assertEqual(_STATUSES, ["disabled"])

    def test_inf_rate_disables_sampler(self) -> None:
        with (
            mock.patch.dict("os.environ", {"MLFLOW_TRACKING_URI": "http://mlflow.local"}, clear=False),
            mock.patch.object(ea.eval_online, "policy_from_env", return_value=ea.eval_online.Policy(rate=float("inf"))),
        ):
            self.assertIsNone(ea._eval_policy())
        self.assertEqual(_STATUSES, ["disabled"])

    def test_positive_finite_rate_enables_sampler(self) -> None:
        policy = ea.eval_online.Policy(rate=0.25)
        with (
            mock.patch.dict("os.environ", {"MLFLOW_TRACKING_URI": "http://mlflow.local/"}, clear=False),
            mock.patch.object(ea.eval_online, "policy_from_env", return_value=policy),
        ):
            result = ea._eval_policy()
        self.assertEqual(result, (policy, "http://mlflow.local"))
        self.assertEqual(_STATUSES, [])


if __name__ == "__main__":
    unittest.main()
