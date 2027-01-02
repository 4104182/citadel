"""Regression tests for consistent default alias in citadel.evals.runner._judge_from_env."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock


def _ensure_stub(name: str, attrs: dict[str, object] | None = None) -> None:
    if name in sys.modules:
        return
    try:
        if importlib.util.find_spec(name) is not None:
            return
    except (ImportError, ValueError):
        pass
    mod = types.ModuleType(name)
    for key, val in (attrs or {}).items():
        setattr(mod, key, val)
    sys.modules[name] = mod


def _load_runner():
    class _NoopMetric:
        def __init__(self, *a, **kw):
            pass

        def labels(self, *a, **kw):
            return self

        def inc(self, *a, **kw):
            pass

        def observe(self, *a, **kw):
            pass

    _ensure_stub(
        "prometheus_client",
        {
            "Counter": _NoopMetric,
            "Histogram": _NoopMetric,
            "generate_latest": lambda *a, **kw: b"",
        },
    )
    _ensure_stub("prometheus_client.core", {"CollectorRegistry": _NoopMetric})
    _ensure_stub("prometheus_client.exposition", {"CONTENT_TYPE_LATEST": "text/plain"})
    path = Path(__file__).resolve().parents[1] / "src" / "citadel" / "evals" / "runner.py"
    spec = importlib.util.spec_from_file_location("citadel_evals_runner_alias_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestEvalsRunnerJudgeAlias(unittest.TestCase):
    def _call_judge_from_env(self, raw_alias: str):
        captured: dict[str, object] = {}

        class _FakeClient:
            def __init__(self, **kwargs):
                captured["client_alias"] = kwargs["alias"]

        fake_model = types.ModuleType("citadel.model")
        fake_model.OmniRouteClient = _FakeClient
        runner = _load_runner()
        with (
            mock.patch.dict(sys.modules, {"citadel.model": fake_model}),
            mock.patch.object(runner, "optional_secret", return_value="k"),
        ):
            judge = runner._judge_from_env(raw_alias, "http://presidio:3000")
        return captured["client_alias"], judge._alias

    def test_empty_and_whitespace_alias_use_same_default_for_client_and_judge(self) -> None:
        default_alias = "openrouter/deepseek/deepseek-v4.1-flash-1017"
        for raw_alias in ("", "   "):
            with self.subTest(raw_alias=raw_alias):
                client_alias, judge_alias = self._call_judge_from_env(raw_alias)
                self.assertEqual(client_alias, default_alias)
                self.assertEqual(judge_alias, default_alias)

    def test_explicit_alias_is_stripped_and_passed_to_both(self) -> None:
        client_alias, judge_alias = self._call_judge_from_env("  custom/model-1  ")
        self.assertEqual(client_alias, "custom/model-1")
        self.assertEqual(judge_alias, "custom/model-1")


if __name__ == "__main__":
    unittest.main()
