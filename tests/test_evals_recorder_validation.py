"""Regression tests for row and identifier validation in citadel.evals.recorder."""

from __future__ import annotations

import importlib.util
import pathlib
import sys
import types
import unittest
from contextlib import contextmanager
from typing import Any

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
_MOD_PATH = _REPO_ROOT / "src" / "citadel" / "evals" / "recorder.py"


def _load_recorder() -> types.ModuleType:
    name = "citadel_evals_recorder_val_test"
    saved = {
        k: sys.modules.get(k)
        for k in (
            "citadel",
            "citadel.db",
            "citadel.evals",
            "citadel.evals.schema",
            name,
        )
    }
    try:
        pkg_citadel = types.ModuleType("citadel")
        mod_db = types.ModuleType("citadel.db")

        @contextmanager
        def _fake_conn(_dsn: str, _tenant: str):
            raise AssertionError("tenant_connection must not be called")
            yield  # pragma: no cover

        mod_db.tenant_connection = _fake_conn  # type: ignore[attr-defined]
        pkg_evals = types.ModuleType("citadel.evals")
        mod_schema = types.ModuleType("citadel.evals.schema")
        mod_schema.EVENT_FIELDS = {"tool.call": frozenset()}  # type: ignore[attr-defined]
        mod_schema.check_events = lambda events, tenant="": []  # type: ignore[attr-defined]

        sys.modules["citadel"] = pkg_citadel
        sys.modules["citadel.db"] = mod_db
        sys.modules["citadel.evals"] = pkg_evals
        sys.modules["citadel.evals.schema"] = mod_schema

        spec = importlib.util.spec_from_file_location(name, _MOD_PATH)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        for k, prev in saved.items():
            if prev is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = prev


recorder = _load_recorder()


class TestEvalsRecorderValidation(unittest.TestCase):
    def test_valid_rows_to_events_succeeds(self) -> None:
        events = recorder.rows_to_events(
            [
                ("id-1", "tool.call", '{"tool":"read_logs"}'),
                ("id-2", "audit.only", "{}"),
            ]
        )
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["type"], "tool.call")
        self.assertEqual(events[0]["audit_id"], "id-1")

    def test_rows_to_events_rejects_short_row(self) -> None:
        with self.assertRaises(ValueError):
            recorder.rows_to_events([("id-1", "tool.call")])

    def test_rows_to_events_rejects_non_object_payload(self) -> None:
        for bad in ("[1, 2]", "null", '"str"', "123", None):
            with self.subTest(payload=bad):
                with self.assertRaises(ValueError):
                    recorder.rows_to_events([("id-1", "tool.call", bad)])

    def test_export_run_rejects_blank_or_non_string_ids(self) -> None:
        for tenant, run_id in (("", "r1"), ("   ", "r1"), ("t1", ""), ("t1", "   ")):
            with self.subTest(tenant=tenant, run_id=run_id):
                with self.assertRaises(ValueError):
                    recorder.export_run(dsn="postgres://unused", tenant_id=tenant, run_id=run_id)

    def test_main_rejects_blank_tenant_or_run(self) -> None:
        self.assertEqual(
            recorder.main(["--tenant", "   ", "--run", "r1", "--dsn", "postgres://x"]), 2
        )
        self.assertEqual(
            recorder.main(["--tenant", "t1", "--run", "   ", "--dsn", "postgres://x"]), 2
        )


if __name__ == "__main__":
    unittest.main()
