"""Regression tests for model.client HTTP hardening and fixed @dataclass decorators."""
from __future__ import annotations

import dataclasses
import importlib.util
import io
import json
import sys
import types
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


class _FakeResponse(io.BytesIO):
    def __init__(self, payload: bytes) -> None:
        super().__init__(payload)
        self.read_sizes: list[int | None] = []

    def read(self, size: int | None = -1) -> bytes:
        self.read_sizes.append(size)
        return super().read(size)

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


class _ClosingHttpError(urllib.error.HTTPError):
    def __init__(self) -> None:
        super().__init__("http://example.invalid/v1/chat/completions", 502, "Bad Gateway", {}, io.BytesIO(b""))
        self.was_closed = False

    def close(self) -> None:
        self.was_closed = True
        super().close()


def _load(name: str, rel_path: str, extra: dict[str, types.ModuleType]):
    with patch.dict(sys.modules, extra):
        spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod


class OmniRouteClientAndDataclassTests(unittest.TestCase):
    def setUp(self) -> None:
        schema_mod = types.ModuleType("citadel.evals.schema")
        schema_mod.Case = object
        schema_mod.DatasetError = RuntimeError
        evals_pkg = types.ModuleType("citadel.evals")
        evals_pkg.__path__ = [str(SRC / "citadel" / "evals")]
        graders_mod = types.ModuleType("citadel.evals.graders")
        graders_mod.Grade = object
        dlp_mod = types.ModuleType("citadel.dlp")
        dlp_mod.gate = lambda *_a, **_k: None
        self.baseline = _load(
            "_citadel_evals_baseline_under_test",
            "src/citadel/evals/baseline.py",
            {
                "citadel.evals": evals_pkg,
                "citadel.evals.schema": schema_mod,
                "citadel.evals.graders": graders_mod,
            },
        )
        self.catalog = _load(
            "_citadel_policy_catalog_under_test",
            "src/citadel/policy/catalog.py",
            {},
        )
        model_pkg = types.ModuleType("citadel.model")
        model_pkg.__path__ = [str(SRC / "citadel" / "model")]
        model_types = _load("citadel.model.types", "src/citadel/model/types.py", {"citadel.model": model_pkg})
        self.model_client = _load(
            "_citadel_model_client_under_test",
            "src/citadel/model/client.py",
            {"citadel.dlp": dlp_mod, "citadel.model": model_pkg, "citadel.model.types": model_types},
        )

    def test_baseline_key_and_catalog_param_are_frozen_dataclasses(self) -> None:
        self.assertTrue(dataclasses.is_dataclass(self.baseline.Key))
        self.assertTrue(dataclasses.is_dataclass(self.catalog.Param))
        key = self.baseline.Key(dataset="ds", prompts="p1", model="m1")
        param = self.catalog.Param(name="query", kind="text")
        self.assertEqual(key.judge, self.baseline.OFFLINE)
        self.assertEqual(param.max_length, 64)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            key.dataset = "other"
        with self.assertRaises(dataclasses.FrozenInstanceError):
            param.name = "other"

    def test_model_client_closes_http_error_stream(self) -> None:
        err = _ClosingHttpError()
        gw = self.model_client.OmniRouteClient(
            base_url="http://example.invalid",
            api_key="test-key",
            alias="auto",
            analyzer_url="http://analyzer.invalid",
            opener=lambda *_a, **_k: (_ for _ in ()).throw(err),
        )
        with patch.object(self.model_client.dlp, "gate", return_value=None):
            with self.assertRaises(self.model_client.ModelUnavailable):
                gw.complete(messages=[{"role": "user", "content": "hi"}])
        self.assertTrue(err.was_closed)

    def test_model_client_bounds_response_read_and_rejects_oversized(self) -> None:
        resp = _FakeResponse(b"{" + b"a" * (self.model_client.MAX_RESPONSE_BYTES + 10) + b"}")
        gw = self.model_client.OmniRouteClient(
            base_url="http://example.invalid",
            api_key="test-key",
            alias="auto",
            analyzer_url="http://analyzer.invalid",
            opener=lambda *_a, **_k: resp,
        )
        with patch.object(self.model_client.dlp, "gate", return_value=None):
            with self.assertRaises(self.model_client.ModelUnavailable):
                gw.complete(messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(resp.read_sizes, [self.model_client.MAX_RESPONSE_BYTES + 1])

    def test_model_client_accepts_valid_payload_within_limit(self) -> None:
        body = json.dumps(
            {
                "model": "auto",
                "choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
            }
        ).encode("utf-8")
        resp = _FakeResponse(body)
        gw = self.model_client.OmniRouteClient(
            base_url="http://example.invalid",
            api_key="test-key",
            alias="auto",
            analyzer_url="http://analyzer.invalid",
            opener=lambda *_a, **_k: resp,
        )
        with patch.object(self.model_client.dlp, "gate", return_value=None):
            reply = gw.complete(messages=[{"role": "user", "content": "hi"}])
        self.assertEqual(reply.content, "ok")


if __name__ == "__main__":
    unittest.main()
