import importlib.util
import os
import pathlib
import sys
import types
import unittest
from unittest.mock import patch


MOD_PATH = pathlib.Path(__file__).resolve().parents[1] / "src" / "citadel" / "worker.py"


def _stub_module(name: str, **attrs) -> types.ModuleType:
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


def _load_worker():
    captured = {}

    class _AnswerCache:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    stubs = {
        "temporalio": _stub_module("temporalio"),
        "temporalio.client": _stub_module("temporalio.client", Client=object),
        "temporalio.worker": _stub_module("temporalio.worker", Worker=object),
        "citadel": _stub_module(
            "citadel",
            dlp=_stub_module("citadel.dlp"),
            metrics=_stub_module("citadel.metrics"),
            telemetry=_stub_module("citadel.telemetry"),
        ),
        "citadel.audit": _stub_module("citadel.audit", AuditLedger=object),
        "citadel.env": _stub_module("citadel.env", secret=lambda *a, **k: ""),
        "citadel.policy": _stub_module("citadel.policy", RelationChecker=object, RunStore=object),
        "citadel.policy.openfga": _stub_module(
            "citadel.policy.openfga", build_checker=lambda *a, **k: None
        ),
        "citadel.runs": _stub_module("citadel.runs", PostgresRunStore=object),
        "citadel.workflows": _stub_module(
            "citadel.workflows",
            activities=object(),
            eval_activities=object(),
            evals=object(),
            model_step=object(),
            orchestrator=object(),
            specialist=object(),
        ),
        "citadel.workflows.types": _stub_module("citadel.workflows.types", WORKER_QUEUES={}),
        "citadel.cache": _stub_module(
            "citadel.cache",
            AnswerCache=_AnswerCache,
            PostgresCacheStore=lambda dsn: ("store", dsn),
        ),
    }
    saved = {name: sys.modules.get(name) for name in stubs}
    saved["_citadel_worker_cache_env_test"] = sys.modules.get("_citadel_worker_cache_env_test")
    try:
        sys.modules.update(stubs)
        spec = importlib.util.spec_from_file_location("_citadel_worker_cache_env_test", MOD_PATH)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module, captured
    finally:
        for name, old in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


class TestWorkerCacheEnvValidation(unittest.TestCase):
    def test_invalid_or_non_positive_ttl_falls_back_to_default(self):
        mod, captured = _load_worker()
        for raw in ("", "   ", "bad", "0", "-10"):
            with self.subTest(raw=raw):
                captured.clear()
                with patch.dict(
                    os.environ,
                    {"CITADEL_CACHE_TTL_SECONDS": raw, "CITADEL_CACHE_SIMILARITY": "0.95"},
                    clear=False,
                ):
                    with patch.dict(sys.modules, {"citadel.cache": _stub_module(
                        "citadel.cache",
                        AnswerCache=lambda **kw: captured.update(kw),
                        PostgresCacheStore=lambda dsn: ("store", dsn),
                    )}):
                        mod._answer_cache("postgresql://unused", object())
                self.assertEqual(captured["ttl_seconds"], 3600)

    def test_invalid_or_out_of_range_similarity_falls_back_to_default(self):
        mod, captured = _load_worker()
        for raw in ("", "   ", "bad", "nan", "inf", "-inf", "0", "-0.5", "1.5"):
            with self.subTest(raw=raw):
                captured.clear()
                with patch.dict(
                    os.environ,
                    {"CITADEL_CACHE_TTL_SECONDS": "3600", "CITADEL_CACHE_SIMILARITY": raw},
                    clear=False,
                ):
                    with patch.dict(sys.modules, {"citadel.cache": _stub_module(
                        "citadel.cache",
                        AnswerCache=lambda **kw: captured.update(kw),
                        PostgresCacheStore=lambda dsn: ("store", dsn),
                    )}):
                        mod._answer_cache("postgresql://unused", object())
                self.assertEqual(captured["similarity"], 0.95)

    def test_valid_cache_env_values_are_used(self):
        mod, captured = _load_worker()
        with patch.dict(
            os.environ,
            {"CITADEL_CACHE_TTL_SECONDS": " 1800 ", "CITADEL_CACHE_SIMILARITY": " 0.88 "},
            clear=False,
        ):
            with patch.dict(sys.modules, {"citadel.cache": _stub_module(
                "citadel.cache",
                AnswerCache=lambda **kw: captured.update(kw),
                PostgresCacheStore=lambda dsn: ("store", dsn),
            )}):
                mod._answer_cache("postgresql://unused", object())
        self.assertEqual(captured["ttl_seconds"], 1800)
        self.assertEqual(captured["similarity"], 0.88)


if __name__ == "__main__":
    unittest.main()
