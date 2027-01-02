"""Regression tests for corrupt payload handling in eval_activities._previous_rows."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from pathlib import Path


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


def _load_eval_activities():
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
    _ensure_stub("psycopg", {"Connection": object, "connect": lambda *a, **kw: None})
    _ensure_stub("temporalio")
    _ensure_stub(
        "temporalio.activity",
        {"defn": lambda *a, **kw: (lambda fn: fn)},
    )

    path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "citadel"
        / "workflows"
        / "eval_activities.py"
    )
    spec = importlib.util.spec_from_file_location("citadel_eval_activities_prev_rows_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestEvalActivitiesPreviousRows(unittest.TestCase):
    def test_skips_corrupt_non_json_and_non_string_payloads(self) -> None:
        mod = _load_eval_activities()
        valid_row = {
            "day": "2027-01-01",
            "key": {"dataset": "d1", "prompts": "p1", "model": "m1", "judge": "j1"},
            "scores": {"g1": {"passed": 1, "total": 1, "gating": True}},
        }
        rows = [
            (1, "{not-valid-json"),
            (2, '{"x": NaN}'),
            (3, None),
            (4, 12345),
            (5, valid_row),
        ]
        result = mod._previous_rows(rows)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].recorded, "2027-01-01")


if __name__ == "__main__":
    unittest.main()
