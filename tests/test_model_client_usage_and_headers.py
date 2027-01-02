"""Regression tests for usage numeric bounds and header validation in citadel.model.client."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest
from dataclasses import dataclass
from unittest import mock

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"


def _load_model_client() -> types.ModuleType:
    saved = {
        name: sys.modules.get(name)
        for name in ("citadel", "citadel.dlp", "citadel.model", "citadel.model.types")
    }
    try:
        citadel_pkg = types.ModuleType("citadel")
        citadel_pkg.__path__ = [str(_SRC / "citadel")]
        sys.modules["citadel"] = citadel_pkg

        dlp_stub = types.ModuleType("citadel.dlp")
        dlp_stub.gate = lambda *a, **kw: ("", {})
        sys.modules["citadel.dlp"] = dlp_stub

        model_pkg = types.ModuleType("citadel.model")
        model_pkg.__path__ = [str(_SRC / "citadel" / "model")]
        sys.modules["citadel.model"] = model_pkg

        types_stub = types.ModuleType("citadel.model.types")

        @dataclass(frozen=True)
        class Usage:
            prompt_tokens: int = 0
            completion_tokens: int = 0
            cached_tokens: int = 0
            cost_usd: float | None = None
            cost_source: str = "unreported"

        @dataclass(frozen=True)
        class RequestedTool:
            name: str
            arguments: dict[str, object]
            call_id: str = ""

        @dataclass(frozen=True)
        class Reply:
            content: str
            tools: tuple[RequestedTool, ...]
            usage: Usage
            model: str
            latency_ms: int

        types_stub.Usage = Usage
        types_stub.RequestedTool = RequestedTool
        types_stub.Reply = Reply
        sys.modules["citadel.model.types"] = types_stub

        spec = importlib.util.spec_from_file_location(
            "citadel_model_client_usage_test",
            _SRC / "citadel" / "model" / "client.py",
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for name, previous in saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous


model_client = _load_model_client()


class ModelClientUsageAndHeaderTests(unittest.TestCase):
    def test_parse_usage_rejects_nonfinite_and_negative_cost(self) -> None:
        for bad_cost in (float("nan"), float("inf"), float("-inf"), -0.01):
            with self.subTest(bad_cost=bad_cost):
                usage = model_client.parse_usage(
                    {"prompt_tokens": 10, "completion_tokens": 5, "cost": bad_cost}
                )
                self.assertIsNone(usage.cost_usd)
                self.assertEqual(usage.cost_source, "unreported")

    def test_parse_usage_clamps_nonfinite_and_negative_tokens(self) -> None:
        for bad_tokens in (float("nan"), float("inf"), float("-inf"), -5):
            with self.subTest(bad_tokens=bad_tokens):
                usage = model_client.parse_usage(
                    {
                        "prompt_tokens": bad_tokens,
                        "completion_tokens": bad_tokens,
                        "prompt_tokens_details": {"cached_tokens": bad_tokens},
                    }
                )
                self.assertEqual(usage.prompt_tokens, 0)
                self.assertEqual(usage.completion_tokens, 0)
                self.assertEqual(usage.cached_tokens, 0)

    def test_complete_rejects_header_control_characters(self) -> None:
        client_bad_key = model_client.OmniRouteClient(
            base_url="http://gateway.local/v1",
            api_key="sk-test\r\nX-Injected: 1",
            analyzer_url="http://presidio.local",
            opener=lambda *a, **kw: None,
        )
        with mock.patch.object(model_client.dlp, "gate"):
            with self.assertRaises(ValueError):
                client_bad_key.complete(messages=[{"role": "user", "content": "hi"}])

        client_bad_run = model_client.OmniRouteClient(
            base_url="http://gateway.local/v1",
            api_key="sk-test",
            analyzer_url="http://presidio.local",
            opener=lambda *a, **kw: None,
        )
        with mock.patch.object(model_client.dlp, "gate"):
            with self.assertRaises(ValueError):
                client_bad_run.complete(
                    messages=[{"role": "user", "content": "hi"}],
                    run_id="run-1\nX-Evil: true",
                )


if __name__ == "__main__":
    unittest.main()
