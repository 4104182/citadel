"""Regression tests for malformed findings, rows, ledger payloads, and non-dict fetch responses in scripts/read-eval-samples.py."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import types
import unittest
from contextlib import contextmanager
from unittest import mock

_ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load_reader() -> types.ModuleType:
    saved = {
        name: sys.modules.get(name)
        for name in ("citadel", "citadel.db", "citadel.env", "citadel.evals", "citadel.evals.online")
    }
    try:
        for name in ("citadel", "citadel.evals"):
            pkg = types.ModuleType(name)
            pkg.__path__ = []
            sys.modules[name] = pkg

        db_stub = types.ModuleType("citadel.db")

        @contextmanager
        def _fake_conn(dsn: str, tenant_id: str):  # type: ignore[no-untyped-def]
            yield None

        db_stub.tenant_connection = _fake_conn
        sys.modules["citadel.db"] = db_stub

        env_stub = types.ModuleType("citadel.env")
        env_stub.optional_secret = lambda name: ""
        sys.modules["citadel.env"] = env_stub

        online_stub = types.ModuleType("citadel.evals.online")
        sys.modules["citadel.evals.online"] = online_stub

        spec = importlib.util.spec_from_file_location(
            "read_eval_samples_hardening_test",
            _ROOT / "scripts" / "read-eval-samples.py",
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


reader = _load_reader()


class _FakeConn:
    def __init__(self, rows: list[tuple[object, ...]]) -> None:
        self._rows = rows

    def execute(self, sql: str, params: tuple[object, ...]) -> _FakeConn:
        return self

    def fetchall(self) -> list[tuple[object, ...]]:
        return self._rows


class _FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body
        self.read_args: list[object] = []

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def read(self, amt: int = -1) -> bytes:
        self.read_args.append(amt)
        return self._body


class ReadEvalSamplesHardeningTests(unittest.TestCase):
    def test_body_handles_non_dict_findings_items(self) -> None:
        html_out = reader._body({"type": "dlp.event", "findings": ["EMAIL_ADDRESS", {"category": "PERSON"}]})
        self.assertIn("EMAIL_ADDRESS", html_out)
        self.assertIn("PERSON", html_out)

    def test_render_html_handles_null_inputs_outputs_and_trajectory(self) -> None:
        rows = [
            {"inputs": None, "outputs": None},
            {"inputs": {"run_id": "r1"}, "outputs": {"trajectory": None}},
        ]
        rendered = reader.render_html(rows)
        self.assertIn("2 row(s)", rendered)

    def test_dataset_ids_skips_malformed_ledger_rows(self) -> None:
        rows = [
            ("not-json",),
            ("[1, 2, 3]",),
            (None,),
            (json.dumps({"dataset_id": "d-1"}),),
            (json.dumps({"dataset_id": "d-1"}),),
            (json.dumps({"dataset_id": "d-2"}),),
        ]

        @contextmanager
        def fake_tenant_conn(dsn: str, tenant_id: str):  # type: ignore[no-untyped-def]
            yield _FakeConn(rows)

        with mock.patch.object(reader, "tenant_connection", fake_tenant_conn):
            self.assertEqual(reader.dataset_ids("dsn", "tenant"), ["d-1", "d-2"])

    def test_fetch_rejects_non_dict_json_and_bounds_read(self) -> None:
        resp = _FakeResponse(b'[["a", 1]]')
        with mock.patch.object(reader.urllib.request, "urlopen", return_value=resp):
            with self.assertRaises(ValueError):
                reader.fetch(reader.urllib.request.Request("http://mlflow.local/x"))
        self.assertEqual(resp.read_args, [reader.MAX_RESPONSE_BYTES + 1])


if __name__ == "__main__":
    unittest.main()
