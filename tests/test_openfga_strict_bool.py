"""Regression tests for strict boolean allowed check in OpenFgaChecker._check."""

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


def _load_openfga():
    class _NoopMetric:
        def __init__(self, *args, **kwargs):
            pass

        def labels(self, *args, **kwargs):
            return self

        def inc(self, *args, **kwargs):
            pass

        def observe(self, *args, **kwargs):
            pass

    _ensure_stub(
        "prometheus_client",
        {
            "Counter": _NoopMetric,
            "Histogram": _NoopMetric,
            "generate_latest": lambda *args, **kwargs: b"",
        },
    )
    _ensure_stub("prometheus_client.core", {"CollectorRegistry": _NoopMetric})
    _ensure_stub("prometheus_client.exposition", {"CONTENT_TYPE_LATEST": "text/plain"})
    _ensure_stub("openfga_sdk")
    _ensure_stub("openfga_sdk.client")
    _ensure_stub(
        "openfga_sdk.client.models",
        {"ClientCheckRequest": lambda **kwargs: types.SimpleNamespace(**kwargs)},
    )
    _ensure_stub(
        "openfga_sdk.client.models.list_objects_request",
        {"ClientListObjectsRequest": lambda **kwargs: types.SimpleNamespace(**kwargs)},
    )
    _ensure_stub("openfga_sdk.sync", {"OpenFgaClient": object})

    path = Path(__file__).resolve().parents[1] / "src" / "citadel" / "policy" / "openfga.py"
    spec = importlib.util.spec_from_file_location("citadel_policy_openfga_strict_bool", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.OpenFgaChecker


class _FakeClient:
    def __init__(self, allowed):
        self._allowed = allowed

    def check(self, req):
        return types.SimpleNamespace(allowed=self._allowed)


class TestOpenFgaStrictBool(unittest.TestCase):
    def test_accepts_strict_true_and_rejects_false(self) -> None:
        OpenFgaChecker = _load_openfga()
        self.assertTrue(OpenFgaChecker(_FakeClient(True)).can_call(user="user:a", obj="tool:t"))
        self.assertFalse(OpenFgaChecker(_FakeClient(False)).can_call(user="user:a", obj="tool:t"))
        self.assertFalse(OpenFgaChecker(_FakeClient(None)).can_call(user="user:a", obj="tool:t"))

    def test_rejects_truthy_non_bool_allowed_values(self) -> None:
        OpenFgaChecker = _load_openfga()
        for bad in ("false", "true", "0", 1, [False], {"allowed": True}):
            with self.subTest(bad=bad):
                checker = OpenFgaChecker(_FakeClient(bad))
                self.assertFalse(checker.can_call(user="user:a", obj="tool:t"))
                self.assertFalse(checker.can_approve(agent="agent:a", obj="tool:t"))


if __name__ == "__main__":
    unittest.main()
