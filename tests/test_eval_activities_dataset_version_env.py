import importlib.util
import os
import pathlib
import sys
import types
import unittest
from dataclasses import dataclass
from unittest.mock import patch


MOD_PATH = (
    pathlib.Path(__file__).resolve().parents[1]
    / "src"
    / "citadel"
    / "workflows"
    / "eval_activities.py"
)


def _stub_module(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


@dataclass(frozen=True)
class _Meta:
    model_alias: str
    prompt_pack_version: str
    dataset_version: int
    judge: tuple[str, ...]


def _load_module():
    activity_stub = types.SimpleNamespace(
        defn=lambda *a, **k: (lambda fn: fn) if (not a or not callable(a[0])) else a[0]
    )
    stubs = {
        "temporalio": _stub_module("temporalio", activity=activity_stub),
        "citadel": _stub_module(
            "citadel",
            dlp=_stub_module("citadel.dlp"),
            metrics=_stub_module("citadel.metrics"),
        ),
        "citadel.audit": _stub_module("citadel.audit", AuditLedger=object),
        "citadel.db": _stub_module("citadel.db", tenant_connection=None),
        "citadel.evals": _stub_module(
            "citadel.evals",
            baseline=_stub_module("citadel.evals.baseline"),
            online=_stub_module("citadel.evals.online", Meta=_Meta),
        ),
        "citadel.evals.recorder": _stub_module("citadel.evals.recorder", export_run=None),
        "citadel.workflows": _stub_module("citadel.workflows"),
        "citadel.workflows.types": _stub_module(
            "citadel.workflows.types", MAX_ATTEMPTS=3, EvalSample=object
        ),
    }
    saved = {name: sys.modules.get(name) for name in stubs}
    saved["_citadel_eval_activities_env_test"] = sys.modules.get("_citadel_eval_activities_env_test")
    try:
        sys.modules.update(stubs)
        spec = importlib.util.spec_from_file_location("_citadel_eval_activities_env_test", MOD_PATH)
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


class TestEvalActivitiesDatasetVersionEnv(unittest.TestCase):
    def test_invalid_or_non_positive_env_falls_back_to_default(self):
        mod = _load_module()
        for raw in ("", "   ", "abc", "0", "-5"):
            with self.subTest(raw=raw):
                with patch.dict(os.environ, {"CITADEL_EVAL_DATASET_VERSION": raw}, clear=False):
                    meta = mod._sample_meta([])
                    self.assertEqual(meta.dataset_version, 1)

    def test_valid_positive_env_is_used(self):
        mod = _load_module()
        with patch.dict(os.environ, {"CITADEL_EVAL_DATASET_VERSION": " 3 "}, clear=False):
            self.assertEqual(mod._sample_meta([]).dataset_version, 3)
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CITADEL_EVAL_DATASET_VERSION", None)
            self.assertEqual(mod._sample_meta([]).dataset_version, 1)


if __name__ == "__main__":
    unittest.main()
