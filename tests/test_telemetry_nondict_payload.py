"""Regression tests for non-dict payload gating/summarisation in telemetry._payload."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import types
import unittest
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


def _load_telemetry():
    for pkg in (
        "opentelemetry",
        "opentelemetry.exporter",
        "opentelemetry.exporter.otlp",
        "opentelemetry.exporter.otlp.proto",
        "opentelemetry.exporter.otlp.proto.http",
        "opentelemetry.sdk",
    ):
        _ensure_stub(pkg)
    _ensure_stub(
        "opentelemetry.exporter.otlp.proto.http.trace_exporter",
        {"OTLPSpanExporter": object},
    )
    _ensure_stub("opentelemetry.sdk.resources", {"Resource": object})
    _ensure_stub("opentelemetry.sdk.trace", {"TracerProvider": object})
    _ensure_stub(
        "opentelemetry.sdk.trace.export",
        {"BatchSpanProcessor": object, "SpanExporter": object, "SpanExportResult": object},
    )
    _ensure_stub(
        "opentelemetry.sdk.trace.id_generator",
        {"IdGenerator": object, "RandomIdGenerator": object},
    )
    _ensure_stub(
        "opentelemetry.trace",
        {
            "NonRecordingSpan": object,
            "SpanContext": object,
            "TraceFlags": object,
            "Tracer": object,
            "set_span_in_context": lambda span: span,
        },
    )
    from citadel import telemetry

    return telemetry


class TestTelemetryNonDictPayload(unittest.TestCase):
    def setUp(self) -> None:
        self.telemetry = _load_telemetry()
        self.orig_gate = self.telemetry._text_gate
        self.telemetry._text_gate = None

    def tearDown(self) -> None:
        self.telemetry._text_gate = self.orig_gate

    def test_summary_mode_summarises_string_and_list(self) -> None:
        secret = "sk-live-secret-token-12345"
        with mock.patch.dict(os.environ, {"CITADEL_TRACE_CONTENT": "summary"}):
            for payload in (secret, [secret], {"task": secret}):
                with self.subTest(payload=type(payload).__name__):
                    encoded = self.telemetry._payload(payload)
                    self.assertIsNotNone(encoded)
                    assert encoded is not None
                    self.assertNotIn(secret, encoded)
                    parsed = json.loads(encoded)
                    self.assertIsInstance(parsed, dict)

    def test_full_mode_without_gate_summarises_nondict(self) -> None:
        secret = "password=super-secret-value"
        with mock.patch.dict(os.environ, {"CITADEL_TRACE_CONTENT": "full"}):
            encoded = self.telemetry._payload(secret)
            self.assertIsNotNone(encoded)
            assert encoded is not None
            self.assertNotIn(secret, encoded)
            parsed = json.loads(encoded)
            self.assertIn("payload_sha256", parsed)
            self.assertIn("payload_chars", parsed)

    def test_full_mode_applies_gate_and_downgrades_on_refusal(self) -> None:
        secret = "token=abc123"
        with mock.patch.dict(os.environ, {"CITADEL_TRACE_CONTENT": "full"}):
            self.telemetry._text_gate = lambda text: "[REDACTED]"
            self.assertEqual(self.telemetry._payload(secret), "[REDACTED]")

            def _refuse(_text: str) -> str:
                raise ValueError("credential detected")

            self.telemetry._text_gate = _refuse
            encoded = self.telemetry._payload(secret)
            self.assertIsNotNone(encoded)
            assert encoded is not None
            self.assertNotIn(secret, encoded)
            parsed = json.loads(encoded)
            self.assertIn("payload_sha256", parsed)

    def test_none_mode_returns_none(self) -> None:
        with mock.patch.dict(os.environ, {"CITADEL_TRACE_CONTENT": "none"}):
            self.assertIsNone(self.telemetry._payload("hello"))


if __name__ == "__main__":
    unittest.main()
