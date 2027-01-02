"""Regression tests for _output_limit validation in citadel.tools.runner."""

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


def _load_runner():
    class _App:
        def __init__(self, *args, **kwargs):
            pass

        def get(self, *args, **kwargs):
            return lambda fn: fn

        def post(self, *args, **kwargs):
            return lambda fn: fn

    class _HTTPException(Exception):
        def __init__(self, status_code=500, detail=None):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

    _ensure_stub(
        "fastapi",
        {
            "Depends": lambda *a, **kw: None,
            "FastAPI": _App,
            "Header": lambda *a, **kw: None,
            "HTTPException": _HTTPException,
            "status": types.SimpleNamespace(
                HTTP_401_UNAUTHORIZED=401,
                HTTP_403_FORBIDDEN=403,
                HTTP_503_SERVICE_UNAVAILABLE=503,
            ),
        },
    )
    _ensure_stub(
        "pydantic",
        {
            "BaseModel": type("BaseModel", (), {}),
            "ConfigDict": lambda **kw: kw,
            "AfterValidator": lambda fn: fn,
        },
    )
    class _NoopMetric:
        def __init__(self, *a, **kw):
            pass
        def labels(self, *a, **kw):
            return self
        def inc(self, *a, **kw):
            pass
        def observe(self, *a, **kw):
            pass
    _ensure_stub("prometheus_client", {"Counter": _NoopMetric, "Histogram": _NoopMetric, "generate_latest": lambda *a, **kw: b""})
    _ensure_stub("prometheus_client.core", {"CollectorRegistry": _NoopMetric})
    _ensure_stub("prometheus_client.exposition", {"CONTENT_TYPE_LATEST": "text/plain"})
    _ensure_stub("cryptography")
    _ensure_stub("cryptography.hazmat")
    _ensure_stub("cryptography.hazmat.primitives")
    _ensure_stub("cryptography.hazmat.primitives.asymmetric")
    _ensure_stub(
        "cryptography.hazmat.primitives.asymmetric.ed25519",
        {"Ed25519PublicKey": object},
    )
    _ensure_stub("citadel.dlp", {"DlpBlocked": Exception, "gate": lambda t, **kw: (t, {})})
    _ensure_stub(
        "citadel.identity.bearer",
        {"require_run_token": lambda *a, **kw: None},
    )
    _ensure_stub(
        "citadel.identity.run_token",
        {
            "RUNNER_AUDIENCE": "runner",
            "RunContext": object,
            "bind_identity": lambda *a, **kw: None,
        },
    )
    _ensure_stub(
        "citadel.policy.catalog",
        {"load_catalog": lambda: {}},
    )
    _ensure_stub(
        "citadel.tools.codemode",
        {"CODE_MAX_SOURCE_CHARS": 1000, "CodeModeError": Exception, "CodeResult": object, "run": lambda c: None},
    )
    path = Path(__file__).resolve().parents[1] / "src" / "citadel" / "tools" / "runner.py"
    spec = importlib.util.spec_from_file_location("citadel_tools_runner_limit_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestRunnerOutputLimit(unittest.TestCase):
    def test_valid_limits_and_default_fallback(self) -> None:
        runner = _load_runner()
        self.assertEqual(runner._output_limit(types.SimpleNamespace(output_limit=None)), runner.MAX_OUTPUT_BYTES)
        self.assertEqual(runner._output_limit(types.SimpleNamespace(output_limit=0)), runner.MAX_OUTPUT_BYTES)
        self.assertEqual(runner._output_limit(types.SimpleNamespace(output_limit=4096)), 4096)

    def test_rejects_negative_bool_and_non_int_limits(self) -> None:
        runner = _load_runner()
        for bad in (-1, -100, True, "4096", 12.5):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    runner._output_limit(types.SimpleNamespace(output_limit=bad))


if __name__ == "__main__":
    unittest.main()
